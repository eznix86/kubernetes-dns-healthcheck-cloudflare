import logging

from app.interfaces import (
    CloudflareGateway,
    KubernetesGateway,
    NodesProvider,
    StateStore,
)
from app.reconcilers.domain import reconcile_domain


def reconcile_once(
    *,
    cloudflare: CloudflareGateway,
    kubernetes: KubernetesGateway,
    nodes: NodesProvider,
    state_store: StateStore,
    cooldown: int,
    logger: logging.Logger,
) -> None:
    state = state_store.load()
    desired_ips = nodes.desired_ips()
    domains = kubernetes.managed_hostnames()

    if not domains:
        logger.warning("No managed domains found - check your annotations")

    for domain in sorted(domains):
        try:
            reconcile_domain(
                cloudflare=cloudflare,
                state_store=state_store,
                cooldown=cooldown,
                domain=domain,
                desired_ips=desired_ips,
                state=state,
                logger=logger,
            )
        except Exception as exc:
            logger.error("Error processing %s: %s", domain, exc)
