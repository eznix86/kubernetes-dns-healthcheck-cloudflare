import logging

from dependency_injector import providers

from app.config import Settings, load_settings
from app.di import container, reset_container
from app.facades import Clock, Cloudflare, Kubernetes, Nodes, State
from app.reconcilers.once import reconcile_once
from app.services.cloudflare import CloudflareService, create_cloudflare_session
from app.services.kubernetes import KubernetesService, create_kubernetes_clients
from app.services.nodes import NodesService
from app.services.state import FileStateStore, SystemClock

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def bootstrap(settings: Settings) -> None:
    reset_container()
    session = create_cloudflare_session(settings.token)
    networking, custom = create_kubernetes_clients()

    container.cloudflare.override(providers.Object(CloudflareService(session=session)))
    container.kubernetes.override(
        providers.Object(KubernetesService(networking=networking, custom=custom))
    )
    container.nodes.override(providers.Object(NodesService(settings.nodes)))
    container.state.override(providers.Object(FileStateStore(settings.state_file)))
    container.clock.override(providers.Object(SystemClock()))


def run_forever(settings: Settings) -> None:
    log.info(
        "Starting - nodes: %s | interval: %ss | cooldown: %ss",
        sorted(settings.nodes.keys()),
        settings.interval,
        settings.cooldown,
    )

    while True:
        reconcile_once(
            cloudflare=Cloudflare.root(),
            kubernetes=Kubernetes.root(),
            nodes=Nodes.root(),
            state_store=State.root(),
            cooldown=settings.cooldown,
            logger=log,
        )
        Clock.root().sleep(settings.interval)


def main() -> None:
    settings = load_settings()
    bootstrap(settings)
    run_forever(settings)


if __name__ == "__main__":
    main()
