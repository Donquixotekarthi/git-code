import threading
import time
from datetime import datetime
from pathlib import Path

import pytest

from agent.interfaces.model_components import (
    GenerationConfig,
    InferenceEngine,
    LoadedModel,
    ModelConfig,
    ModelLoader,
    Tokenizer,
)
from agent.interfaces.model_interface import ModelInterface
from agent.providers.errors import ModelUnavailableError
from agent.providers.gitcode import (
    LOAD_FAILED_MESSAGE,
    UNAVAILABLE_MESSAGE,
    GitCodeModelProvider,
    model_config_from_env,
)


# Test doubles. They exist only to exercise the plumbing in this file;
# they are not models, are never registered, and ship nowhere.

class FakeTokenizer:
    vocab_size = 256

    def __init__(self):
        self.encoded = []

    def encode(self, text):
        self.encoded.append(text)
        return [ord(char) for char in text]

    def decode(self, token_ids):
        return "".join(chr(token_id) for token_id in token_ids)


class CannedEngine:
    def __init__(self, output_ids):
        self.output_ids = output_ids
        self.calls = []

    def generate_ids(self, prompt_ids, config):
        self.calls.append((list(prompt_ids), config))
        return list(self.output_ids)


class FakeLoader:
    def __init__(self, engine=None, error=None):
        self.engine = engine or CannedEngine([79, 75])
        self.tokenizer = FakeTokenizer()
        self.error = error
        self.load_calls = 0

    def load(self, config):
        self.load_calls += 1

        if self.error:
            raise self.error

        return LoadedModel(tokenizer=self.tokenizer, engine=self.engine)


def ready_provider(tmp_path, loader=None):
    loader = loader or FakeLoader()
    config = ModelConfig(model_name="test-model", weights_path=tmp_path)
    return GitCodeModelProvider(config, loader), loader


def test_doubles_satisfy_component_protocols():
    assert isinstance(FakeTokenizer(), Tokenizer)
    assert isinstance(CannedEngine([]), InferenceEngine)
    assert isinstance(FakeLoader(), ModelLoader)


def test_generation_config_validation():
    assert GenerationConfig().max_new_tokens >= 1

    with pytest.raises(ValueError):
        GenerationConfig(max_new_tokens=0)

    with pytest.raises(ValueError):
        GenerationConfig(temperature=-0.1)


def test_provider_implements_model_interface():
    assert isinstance(GitCodeModelProvider(), ModelInterface)


def test_construction_does_not_load_anything(tmp_path):
    provider, loader = ready_provider(tmp_path)

    assert loader.load_calls == 0
    assert provider.availability_problem() is None


def test_unavailable_when_no_path_is_set():
    provider = GitCodeModelProvider(ModelConfig())

    assert provider.availability_problem() is not None

    with pytest.raises(ModelUnavailableError) as error:
        provider.generate("Explain Python")

    assert str(error.value) == UNAVAILABLE_MESSAGE


def test_unavailable_when_path_does_not_exist(tmp_path):
    missing = tmp_path / "private-weights-dir" / "model"
    provider = GitCodeModelProvider(
        ModelConfig(weights_path=missing),
        FakeLoader(),
    )

    with pytest.raises(ModelUnavailableError) as error:
        provider.generate("Explain Python")

    message = str(error.value)
    assert message == UNAVAILABLE_MESSAGE
    assert "private-weights-dir" not in message
    assert str(tmp_path) not in message
    assert "private-weights-dir" not in provider.availability_problem()


def test_unavailable_when_no_loader_is_installed(tmp_path):
    provider = GitCodeModelProvider(ModelConfig(weights_path=tmp_path))

    assert "loader" in provider.availability_problem()

    with pytest.raises(ModelUnavailableError):
        provider.generate("Explain Python")


def test_invalid_path_is_handled_safely():
    provider = GitCodeModelProvider(
        ModelConfig(weights_path=Path("bad\0path")),
        FakeLoader(),
    )

    assert provider.availability_problem() is not None

    with pytest.raises(ModelUnavailableError) as error:
        provider.generate("Explain Python")

    assert "bad" not in str(error.value)


def test_loader_failure_hides_details(tmp_path):
    loader = FakeLoader(error=RuntimeError("/secret/location exploded"))
    provider, _ = ready_provider(tmp_path, loader)

    with pytest.raises(ModelUnavailableError) as error:
        provider.generate("Explain Python")

    assert str(error.value) == LOAD_FAILED_MESSAGE
    assert "secret" not in str(error.value)
    assert isinstance(error.value.__cause__, RuntimeError)


def test_generates_through_tokenizer_and_engine(tmp_path):
    provider, loader = ready_provider(tmp_path)

    response = provider.generate("  hi  ")

    assert loader.tokenizer.encoded == ["hi"]
    prompt_ids, config = loader.engine.calls[0]
    assert prompt_ids == [104, 105]
    assert config is provider.config.generation
    assert response.content == "OK"
    assert response.model_name == "test-model"
    assert response.success is True
    datetime.fromisoformat(response.created_at)


def test_model_is_loaded_only_once(tmp_path):
    provider, loader = ready_provider(tmp_path)

    provider.generate("one")
    provider.generate("two")

    assert loader.load_calls == 1


def test_empty_model_output_is_unsuccessful(tmp_path):
    loader = FakeLoader(engine=CannedEngine([32, 32]))
    provider, _ = ready_provider(tmp_path, loader)

    response = provider.generate("hello")

    assert response.success is False


def test_empty_prompt_is_rejected_even_when_unavailable():
    provider = GitCodeModelProvider()

    for prompt in ("", "   ", None):
        with pytest.raises(ValueError):
            provider.generate(prompt)


def test_concurrent_calls_are_serialized(tmp_path):
    class ProbeEngine:
        def __init__(self):
            self.active = 0
            self.max_active = 0
            self.guard = threading.Lock()

        def generate_ids(self, prompt_ids, config):
            with self.guard:
                self.active += 1
                self.max_active = max(self.max_active, self.active)

            time.sleep(0.01)

            with self.guard:
                self.active -= 1

            return [79, 75]

    engine = ProbeEngine()
    provider, loader = ready_provider(tmp_path, FakeLoader(engine=engine))
    results = []
    errors = []

    def worker():
        try:
            results.append(provider.generate("hello"))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=worker) for _ in range(8)]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join(timeout=5)

    assert errors == []
    assert len(results) == 8
    assert all(response.success for response in results)
    assert engine.max_active == 1
    assert loader.load_calls == 1


def test_model_config_from_env_without_path():
    assert model_config_from_env({}).weights_path is None
    assert model_config_from_env({"GITCODE_MODEL_PATH": "  "}).weights_path is None


def test_model_config_from_env_with_path(tmp_path, monkeypatch):
    config = model_config_from_env({"GITCODE_MODEL_PATH": f" {tmp_path} "})
    assert config.weights_path == tmp_path

    monkeypatch.setenv("HOME", str(tmp_path))
    config = model_config_from_env({"GITCODE_MODEL_PATH": "~/models"})
    assert config.weights_path == tmp_path / "models"
