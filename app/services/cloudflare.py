import logging
from typing import Any, Dict

import requests

CF_API_BASE = "https://api.cloudflare.com/client/v4"


def create_cloudflare_session(token: str) -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
    )
    return session


class CloudflareService:
    def __init__(self, session: requests.Session) -> None:
        self.session = session
        self.zone_cache: Dict[str, str] = {}
        self.log = logging.getLogger(__name__)

    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        response = self.session.request(
            method,
            f"{CF_API_BASE}{path}",
            timeout=15,
            **kwargs,
        )
        response.raise_for_status()
        body = response.json()
        if not body.get("success", True):
            raise RuntimeError(f"Cloudflare API error: {body.get('errors', [])}")
        return body

    def get_zone_id(self, domain: str) -> str:
        root = ".".join(domain.split(".")[-2:])
        if root in self.zone_cache:
            return self.zone_cache[root]

        result = self._request("GET", "/zones", params={"name": root})["result"]
        if not result:
            raise RuntimeError(f"No Cloudflare zone found for {root}")

        zone_id = result[0]["id"]
        self.zone_cache[root] = zone_id
        self.log.info("Resolved zone %s -> %s", root, zone_id)
        return zone_id

    def get_current_records(self, zone_id: str, domain: str) -> Dict[str, str]:
        records = self._request(
            "GET",
            f"/zones/{zone_id}/dns_records",
            params={"type": "A", "name": domain},
        )["result"]
        return {record["content"]: record["id"] for record in records}

    def add_record(self, zone_id: str, domain: str, ip: str) -> None:
        self._request(
            "POST",
            f"/zones/{zone_id}/dns_records",
            json={
                "type": "A",
                "name": domain,
                "content": ip,
                "ttl": 60,
                "proxied": False,
            },
        )
        self.log.info("Added   %s -> %s", domain, ip)

    def remove_record(self, zone_id: str, record_id: str, domain: str, ip: str) -> None:
        self._request("DELETE", f"/zones/{zone_id}/dns_records/{record_id}")
        self.log.info("Removed %s -> %s", domain, ip)
