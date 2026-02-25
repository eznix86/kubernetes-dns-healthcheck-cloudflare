from dependency_injector import containers, providers


class AppContainer(containers.DeclarativeContainer):
    cloudflare = providers.Dependency()
    kubernetes = providers.Dependency()
    nodes = providers.Dependency()
    state = providers.Dependency()
    clock = providers.Dependency()


container = AppContainer()


def reset_container() -> None:
    for provider in container.providers.values():
        provider.reset_override()
