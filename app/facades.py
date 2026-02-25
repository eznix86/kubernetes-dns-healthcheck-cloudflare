from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any, Dict, Optional, Set

from dependency_injector import errors, providers

from app.di import container


def _provider(key: str):
    providers_map = {
        "cloudflare": container.cloudflare,
        "kubernetes": container.kubernetes,
        "nodes": container.nodes,
        "state": container.state,
        "clock": container.clock,
    }
    if key not in providers_map:
        raise KeyError(f"No binding for '{key}'")
    return providers_map[key]


def _resolve(key: str) -> Any:
    try:
        return _provider(key)()
    except errors.Error as exc:
        raise KeyError(f"No binding for '{key}'") from exc


def _is_bound(key: str) -> bool:
    try:
        _provider(key)()
        return True
    except (errors.Error, KeyError):
        return False


def _swap(key: str, instance: Any) -> Any:
    previous = _resolve(key) if _is_bound(key) else None
    _provider(key).override(providers.Object(instance))
    return previous


def _restore(key: str) -> None:
    _provider(key).reset_override()


class _SwapContext(AbstractContextManager):
    def __init__(self, key: str, instance: Any) -> None:
        self.key = key
        self.instance = instance
        self._had_previous = False
        self._previous: Any = None

    def __enter__(self) -> Any:
        self._had_previous = _is_bound(self.key)
        self._previous = _swap(self.key, self.instance)
        return self.instance

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._had_previous:
            _swap(self.key, self._previous)
        else:
            _restore(self.key)
        return False


class _BaseFacade:
    key = ""

    @classmethod
    def root(cls) -> Any:
        return _resolve(cls.key)

    @classmethod
    def swap(cls, instance: Any) -> Any:
        return _swap(cls.key, instance)

    @classmethod
    def restore(cls) -> None:
        _restore(cls.key)


class CloudflareFake:
    def __init__(self, records: Optional[Dict[str, Set[str]]] = None) -> None:
        self.records: Dict[str, Set[str]] = {
            domain: set(ips) for domain, ips in (records or {}).items()
        }
        self.added: list[tuple[str, str]] = []
        self.removed: list[tuple[str, str]] = []

    def get_zone_id(self, domain: str) -> str:
        root = ".".join(domain.split(".")[-2:])
        return f"zone-{root}"

    def get_current_records(self, zone_id: str, domain: str) -> Dict[str, str]:
        _ = zone_id
        return {ip: f"record-{ip}" for ip in self.records.get(domain, set())}

    def add_record(self, zone_id: str, domain: str, ip: str) -> None:
        _ = zone_id
        self.records.setdefault(domain, set()).add(ip)
        self.added.append((domain, ip))

    def remove_record(self, zone_id: str, record_id: str, domain: str, ip: str) -> None:
        _ = zone_id
        _ = record_id
        self.records.setdefault(domain, set()).discard(ip)
        self.removed.append((domain, ip))


class KubernetesFake:
    def __init__(self, hosts: Optional[Set[str]] = None) -> None:
        self.hosts = set(hosts or set())

    def managed_hostnames(self) -> Set[str]:
        return set(self.hosts)


class NodesFake:
    def __init__(self, healthy_ips: Optional[Set[str]] = None) -> None:
        self.healthy_ips = set(healthy_ips or set())

    def resolve_ipv4(self, hostname: str) -> Optional[str]:
        _ = hostname
        return None

    def is_healthy(self, ip: str) -> bool:
        return ip in self.healthy_ips

    def desired_ips(self) -> Set[str]:
        return set(self.healthy_ips)


class StateFake:
    def __init__(self, state: Optional[Dict[str, float]] = None) -> None:
        self.state = dict(state or {})

    def load(self) -> Dict[str, float]:
        return self.state

    def save(self, state: Dict[str, float]) -> None:
        self.state = state

    def in_cooldown(self, state: Dict[str, float], key: str, cooldown: int) -> bool:
        _ = state
        _ = key
        _ = cooldown
        return False

    def mark_updated(self, state: Dict[str, float], key: str) -> None:
        state[key] = 1.0
        self.save(state)


class ClockFake:
    def __init__(self) -> None:
        self.slept_for: list[int] = []

    def sleep(self, seconds: int) -> None:
        self.slept_for.append(seconds)


class Cloudflare(_BaseFacade):
    key = "cloudflare"

    @classmethod
    def fake(
        cls,
        records: Optional[Dict[str, Set[str]]] = None,
    ) -> _SwapContext:
        return _SwapContext(cls.key, CloudflareFake(records=records))


class Kubernetes(_BaseFacade):
    key = "kubernetes"

    @classmethod
    def fake(cls, hosts: Optional[Set[str]] = None) -> _SwapContext:
        return _SwapContext(cls.key, KubernetesFake(hosts=hosts))


class Nodes(_BaseFacade):
    key = "nodes"

    @classmethod
    def fake(cls, healthy_ips: Optional[Set[str]] = None) -> _SwapContext:
        return _SwapContext(cls.key, NodesFake(healthy_ips=healthy_ips))


class State(_BaseFacade):
    key = "state"

    @classmethod
    def fake(cls, state: Optional[Dict[str, float]] = None) -> _SwapContext:
        return _SwapContext(cls.key, StateFake(state=state))


class Clock(_BaseFacade):
    key = "clock"

    @classmethod
    def fake(cls) -> _SwapContext:
        return _SwapContext(cls.key, ClockFake())
