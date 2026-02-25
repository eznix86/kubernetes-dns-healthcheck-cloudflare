import logging
import socket
from typing import Dict, Optional, Set


class NodesService:
    def __init__(self, nodes: Dict[str, str]) -> None:
        self.nodes = nodes
        self.log = logging.getLogger(__name__)

    def resolve_ipv4(self, hostname: str) -> Optional[str]:
        try:
            return socket.gethostbyname(hostname)
        except socket.gaierror:
            return None

    def is_healthy(self, ip: str) -> bool:
        for port in (80, 443):
            try:
                with socket.create_connection((ip, port), timeout=5):
                    return True
            except OSError:
                continue
        return False

    def desired_ips(self) -> Set[str]:
        healthy_ips: Set[str] = set()
        for name, ddns_host in self.nodes.items():
            ip = self.resolve_ipv4(ddns_host)
            if not ip:
                self.log.warning("Could not resolve %s (%s), skipping", ddns_host, name)
                continue

            if self.is_healthy(ip):
                self.log.info("OK      %s (%s -> %s)", name, ddns_host, ip)
                healthy_ips.add(ip)
            else:
                self.log.warning("DOWN    %s (%s -> %s)", name, ddns_host, ip)

        return healthy_ips
