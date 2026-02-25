import logging
from typing import Dict, Set, Tuple

from kubernetes import client, config

MANAGED_ANNOTATION = "dns-healthcheck/managed"
HOSTS_ANNOTATION = "dns-healthcheck/hosts"


def create_kubernetes_clients() -> Tuple[
    client.NetworkingV1Api, client.CustomObjectsApi
]:
    config.load_incluster_config()
    return client.NetworkingV1Api(), client.CustomObjectsApi()


def extract_annotated_hosts(annotations: Dict[str, str]) -> Set[str]:
    hosts = annotations.get(HOSTS_ANNOTATION)
    if not hosts:
        return set()
    return {host.strip() for host in hosts.split(",") if host.strip()}


class KubernetesService:
    def __init__(
        self,
        networking: client.NetworkingV1Api,
        custom: client.CustomObjectsApi,
    ) -> None:
        self.networking = networking
        self.custom = custom
        self.log = logging.getLogger(__name__)

    def list_managed_ingress_hosts(self) -> Set[str]:
        hostnames: Set[str] = set()
        for ingress in self.networking.list_ingress_for_all_namespaces().items:
            annotations = ingress.metadata.annotations or {}
            if annotations.get(MANAGED_ANNOTATION) != "true":
                continue

            annotated_hosts = extract_annotated_hosts(annotations)
            if annotated_hosts:
                hostnames.update(annotated_hosts)
                continue

            rules = ingress.spec.rules or []
            hostnames.update(rule.host for rule in rules if rule.host)

        return hostnames

    def list_managed_gateway_hosts(self) -> Set[str]:
        hostnames: Set[str] = set()
        gateway_routes: Tuple[Tuple[str, str, str], ...] = (
            ("gateway.networking.k8s.io", "v1", "httproutes"),
            ("gateway.networking.k8s.io", "v1", "grpcroutes"),
            ("gateway.networking.k8s.io", "v1alpha2", "tlsroutes"),
            ("gateway.networking.k8s.io", "v1alpha2", "tcproutes"),
            ("gateway.networking.k8s.io", "v1alpha2", "udproutes"),
        )
        routes_with_hostnames = {"httproutes", "grpcroutes", "tlsroutes"}

        for group, version, plural in gateway_routes:
            try:
                response = self.custom.list_cluster_custom_object(
                    group, version, plural
                )
            except Exception:
                continue

            for route in response.get("items", []):
                annotations = route.get("metadata", {}).get("annotations", {})
                if annotations.get(MANAGED_ANNOTATION) != "true":
                    continue

                annotated_hosts = extract_annotated_hosts(annotations)
                if annotated_hosts:
                    hostnames.update(annotated_hosts)
                    continue

                if plural in routes_with_hostnames:
                    hostnames.update(route.get("spec", {}).get("hostnames", []))
                    continue

                name = route.get("metadata", {}).get("name", "unknown")
                self.log.warning(
                    "Skipping %s/%s: no hostnames in spec, add %s annotation",
                    plural,
                    name,
                    HOSTS_ANNOTATION,
                )

        return hostnames

    def managed_hostnames(self) -> Set[str]:
        return self.list_managed_ingress_hosts() | self.list_managed_gateway_hosts()
