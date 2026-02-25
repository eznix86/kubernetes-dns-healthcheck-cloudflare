import logging
from typing import Dict, Set

from app.interfaces import CloudflareGateway, StateStore


def reconcile_domain(
    *,
    cloudflare: CloudflareGateway,
    state_store: StateStore,
    cooldown: int,
    domain: str,
    desired_ips: Set[str],
    state: Dict[str, float],
    logger: logging.Logger,
) -> None:
    zone_id = cloudflare.get_zone_id(domain)
    actual = cloudflare.get_current_records(zone_id, domain)
    actual_ips = set(actual.keys())

    to_add = desired_ips - actual_ips
    to_remove = actual_ips - desired_ips

    for ip in to_add:
        key = f"{domain}:{ip}:add"
        if state_store.in_cooldown(state, key, cooldown):
            logger.debug("Cooldown %s -> %s (add)", domain, ip)
            continue
        cloudflare.add_record(zone_id, domain, ip)
        state_store.mark_updated(state, key)

    for ip in to_remove:
        key = f"{domain}:{ip}:remove"
        if state_store.in_cooldown(state, key, cooldown):
            logger.debug("Cooldown %s -> %s (remove)", domain, ip)
            continue
        cloudflare.remove_record(zone_id, actual[ip], domain, ip)
        state_store.mark_updated(state, key)

    if not to_add and not to_remove:
        logger.info("In sync  %s", domain)
