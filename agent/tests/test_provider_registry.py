import pytest

from agent.interfaces.model_interface import MockModel, ModelInterface
from agent.providers.errors import UnknownProviderError
from agent.providers.gitcode import GitCodeModelProvider
from agent.providers.registry import (
    DEFAULT_PROVIDER,
    PROVIDER_ENV_VAR,
    available_providers,
    create_provider,
)


def test_default_provider_is_mock():
    assert DEFAULT_PROVIDER == "mock"
    assert isinstance(create_provider(env={}), MockModel)


def test_blank_env_value_uses_mock():
    for value in ("", "   "):
        provider = create_provider(env={PROVIDER_ENV_VAR: value})
        assert isinstance(provider, MockModel)


def test_names_ignore_case_and_whitespace():
    for value in ("MOCK", " Mock ", "mock"):
        provider = create_provider(env={PROVIDER_ENV_VAR: value})
        assert isinstance(provider, MockModel)


def test_gitcode_provider_is_selected_from_env():
    provider = create_provider(env={PROVIDER_ENV_VAR: "GitCode"})
    assert isinstance(provider, GitCodeModelProvider)


def test_explicit_name_overrides_env():
    provider = create_provider("mock", env={PROVIDER_ENV_VAR: "gitcode"})
    assert isinstance(provider, MockModel)


def test_unknown_provider_lists_valid_names():
    with pytest.raises(UnknownProviderError) as error:
        create_provider(env={PROVIDER_ENV_VAR: "gpt-something"})

    message = str(error.value)
    assert "gpt-something" in message
    for name in available_providers():
        assert name in message


def test_unknown_provider_is_a_value_error_and_message_is_bounded():
    with pytest.raises(ValueError) as error:
        create_provider(env={PROVIDER_ENV_VAR: "x" * 500})

    assert len(str(error.value)) < 200


def test_reads_process_environment_by_default(monkeypatch):
    monkeypatch.setenv(PROVIDER_ENV_VAR, "gitcode")
    assert isinstance(create_provider(), GitCodeModelProvider)

    monkeypatch.delenv(PROVIDER_ENV_VAR)
    assert isinstance(create_provider(), MockModel)


def test_model_path_env_reaches_gitcode_config(tmp_path):
    provider = create_provider(env={
        PROVIDER_ENV_VAR: "gitcode",
        "GITCODE_MODEL_PATH": str(tmp_path),
    })

    assert provider.config.weights_path == tmp_path


def test_every_provider_implements_model_interface():
    for name in available_providers():
        assert isinstance(create_provider(name, env={}), ModelInterface)


def test_mock_provider_behavior_is_unchanged():
    response = create_provider("mock", env={}).generate("  Explain loops  ")

    assert response.success is True
    assert response.model_name == "git-code-mock-v0.1"
    assert response.content == (
        "Git Code Mock Model received your request: Explain loops"
    )
