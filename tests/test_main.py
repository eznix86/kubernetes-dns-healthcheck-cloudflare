from types import SimpleNamespace
from typing import Any, Dict, cast

from dependency_injector import providers

from app.di import container
from app.facades import Cloudflare, Kubernetes, Nodes
from app.reconcilers.domain import reconcile_domain
from app.reconcilers.once import reconcile_once
from app.services.kubernetes import KubernetesService, extract_annotated_hosts
from app.services.nodes import NodesService


class FakeStateStore:
    def __init__(self) -> None:
        self.marked: list[str] = []

    def load(self) -> Dict[str, float]:
        return {}

    def save(self, state: Dict[str, float]) -> None:
        _ = state

    def in_cooldown(self, state: Dict[str, float], key: str, cooldown: int) -> bool:
        _ = state
        _ = key
        _ = cooldown
        return False

    def mark_updated(self, state: Dict[str, float], key: str) -> None:
        _ = state
        self.marked.append(key)


def test_extract_annotated_hosts_trims_and_filters_empty_values():
    annotations = {"dns-healthcheck/hosts": " app.example.com, ,api.example.com ,  "}

    result = extract_annotated_hosts(annotations)

    assert result == {"app.example.com", "api.example.com"}


def test_nodes_service_desired_ips_only_includes_healthy_nodes(mocker):
    nodes = {
        "friend1": "friend1.ddns.net",
        "friend2": "friend2.ddns.net",
        "friend3": "friend3.ddns.net",
    }
    resolved_ips = {
        "friend1.ddns.net": "1.1.1.1",
        "friend2.ddns.net": None,
        "friend3.ddns.net": "3.3.3.3",
    }
    healthy_ips = {"1.1.1.1"}

    service = NodesService(nodes)
    mocker.patch.object(
        service, "resolve_ipv4", side_effect=lambda host: resolved_ips[host]
    )
    mocker.patch.object(service, "is_healthy", side_effect=lambda ip: ip in healthy_ips)

    result = service.desired_ips()

    assert result == {"1.1.1.1"}


def test_reconcile_domain_adds_and_removes_records_when_not_in_cooldown(mocker):
    state = {}
    state_store = FakeStateStore()
    cloudflare = mocker.Mock()
    cloudflare.get_zone_id.return_value = "zone-1"
    cloudflare.get_current_records.return_value = {
        "1.1.1.1": "record-a",
        "2.2.2.2": "record-b",
    }

    reconcile_domain(
        cloudflare=cloudflare,
        state_store=state_store,
        cooldown=60,
        domain="app.example.com",
        desired_ips={"1.1.1.1", "3.3.3.3"},
        state=state,
        logger=cast(Any, mocker.Mock()),
    )

    cloudflare.add_record.assert_called_once_with(
        "zone-1", "app.example.com", "3.3.3.3"
    )
    cloudflare.remove_record.assert_called_once_with(
        "zone-1",
        "record-b",
        "app.example.com",
        "2.2.2.2",
    )
    assert len(state_store.marked) == 2


def test_reconcile_domain_skips_changes_during_cooldown(mocker):
    state = {}
    state_store = FakeStateStore()
    state_store.in_cooldown = lambda state, key, cooldown: True
    cloudflare = mocker.Mock()
    cloudflare.get_zone_id.return_value = "zone-1"
    cloudflare.get_current_records.return_value = {
        "1.1.1.1": "record-a",
        "2.2.2.2": "record-b",
    }

    reconcile_domain(
        cloudflare=cloudflare,
        state_store=state_store,
        cooldown=60,
        domain="app.example.com",
        desired_ips={"1.1.1.1", "3.3.3.3"},
        state=state,
        logger=cast(Any, mocker.Mock()),
    )

    cloudflare.add_record.assert_not_called()
    cloudflare.remove_record.assert_not_called()
    assert state_store.marked == []


def test_list_managed_ingress_hosts_uses_annotation_and_rule_fallback(mocker):
    ingress_with_annotation = SimpleNamespace(
        metadata=SimpleNamespace(
            annotations={
                "dns-healthcheck/managed": "true",
                "dns-healthcheck/hosts": "a.example.com, b.example.com",
            }
        ),
        spec=SimpleNamespace(rules=[SimpleNamespace(host="ignored.example.com")]),
    )
    ingress_with_rules = SimpleNamespace(
        metadata=SimpleNamespace(annotations={"dns-healthcheck/managed": "true"}),
        spec=SimpleNamespace(
            rules=[SimpleNamespace(host="rule.example.com"), SimpleNamespace(host=None)]
        ),
    )
    unmanaged_ingress = SimpleNamespace(
        metadata=SimpleNamespace(annotations={}),
        spec=SimpleNamespace(rules=[SimpleNamespace(host="skip.example.com")]),
    )

    networking = mocker.Mock()
    networking.list_ingress_for_all_namespaces.return_value = SimpleNamespace(
        items=[ingress_with_annotation, ingress_with_rules, unmanaged_ingress]
    )

    service = KubernetesService(networking=networking, custom=cast(Any, mocker.Mock()))
    result = service.list_managed_ingress_hosts()

    assert result == {"a.example.com", "b.example.com", "rule.example.com"}


def test_list_managed_gateway_hosts_collects_supported_and_annotated_hosts(mocker):
    custom = mocker.Mock()

    def list_cluster_custom_object(group, version, plural):
        if plural == "httproutes":
            return {
                "items": [
                    {
                        "metadata": {
                            "annotations": {"dns-healthcheck/managed": "true"}
                        },
                        "spec": {"hostnames": ["http.example.com"]},
                    },
                    {
                        "metadata": {
                            "annotations": {"dns-healthcheck/managed": "false"}
                        },
                        "spec": {"hostnames": ["skip.example.com"]},
                    },
                ]
            }
        if plural == "tcproutes":
            return {
                "items": [
                    {
                        "metadata": {
                            "name": "tcp-route",
                            "annotations": {
                                "dns-healthcheck/managed": "true",
                                "dns-healthcheck/hosts": "tcp.example.com",
                            },
                        },
                        "spec": {},
                    }
                ]
            }
        if plural == "udproutes":
            raise RuntimeError("CRD not installed")
        return {"items": []}

    custom.list_cluster_custom_object.side_effect = list_cluster_custom_object

    service = KubernetesService(networking=cast(Any, mocker.Mock()), custom=custom)
    result = service.list_managed_gateway_hosts()

    assert result == {"http.example.com", "tcp.example.com"}


def test_facade_fake_context_swaps_and_restores():
    container.cloudflare.override(providers.Object(object()))
    original = Cloudflare.root()

    with Cloudflare.fake(records={"app.example.com": {"1.1.1.1"}}) as fake:
        assert Cloudflare.root() is fake

    assert Cloudflare.root() is original


def test_reconcile_once_works_with_facade_fakes(mocker):
    logger = cast(Any, mocker.Mock())
    state_store = FakeStateStore()

    fake_cf: Any = None
    with (
        Cloudflare.fake(records={"app.example.com": {"2.2.2.2"}}),
        Kubernetes.fake(hosts={"app.example.com"}),
        Nodes.fake(healthy_ips={"1.1.1.1"}),
    ):
        reconcile_once(
            cloudflare=Cloudflare.root(),
            kubernetes=Kubernetes.root(),
            nodes=Nodes.root(),
            state_store=state_store,
            cooldown=60,
            logger=logger,
        )
        fake_cf = cast(Any, Cloudflare.root())

    assert ("app.example.com", "1.1.1.1") in fake_cf.added
    assert ("app.example.com", "2.2.2.2") in fake_cf.removed
