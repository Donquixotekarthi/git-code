import os

from agent.interfaces.model_interface import MockModel, ModelInterface
from agent.providers.errors import UnknownProviderError
from agent.providers.gitcode import GitCodeModelProvider, model_config_from_env

PROVIDER_ENV_VAR = "GITCODE_PROVIDER"
DEFAULT_PROVIDER = "mock"

_FACTORIES = {
    "mock": lambda env: MockModel(),
    "gitcode": lambda env: GitCodeModelProvider(model_config_from_env(env)),
}


def available_providers() -> list[str]:
    return sorted(_FACTORIES)


def create_provider(name: str | None = None, env=None) -> ModelInterface:
    """Build a provider by name, or from GITCODE_PROVIDER (default: mock)."""
    env = os.environ if env is None else env
    raw = name if name is not None else env.get(PROVIDER_ENV_VAR, "")
    key = (raw or "").strip().lower() or DEFAULT_PROVIDER

    factory = _FACTORIES.get(key)

    if factory is None:
        raise UnknownProviderError(
            f"Unknown provider {key[:40]!r}. "
            f"Valid providers: {', '.join(available_providers())}."
        )

    return factory(env)
