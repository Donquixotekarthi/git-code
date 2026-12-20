import threading
from datetime import datetime, timezone
from pathlib import Path

from agent.interfaces.model_components import (
    LoadedModel,
    ModelConfig,
    ModelLoader,
)
from agent.interfaces.model_interface import ModelInterface, ModelResponse
from agent.providers.errors import ModelUnavailableError

MODEL_PATH_ENV_VAR = "GITCODE_MODEL_PATH"

UNAVAILABLE_MESSAGE = (
    "The Git Code model is not available: trained weights have not been "
    "installed."
)
LOAD_FAILED_MESSAGE = "The Git Code model could not be loaded."


def model_config_from_env(env) -> ModelConfig:
    raw = (env.get(MODEL_PATH_ENV_VAR) or "").strip()
    weights_path = Path(raw).expanduser() if raw else None
    return ModelConfig(weights_path=weights_path)


class GitCodeModelProvider(ModelInterface):
    """Runs the original Git Code model through a loader.

    No trained model exists yet and no loader is shipped, so until one is
    supplied every call raises ModelUnavailableError. Nothing is generated
    or faked.
    """

    def __init__(self, config: ModelConfig | None = None,
                 loader: ModelLoader | None = None):
        self.config = config or ModelConfig()
        self._loader = loader
        self._loaded: LoadedModel | None = None
        self._lock = threading.Lock()

    def availability_problem(self) -> str | None:
        """Generic, path-free reason the model cannot run, or None."""
        if self._loaded is not None:
            return None

        path = self.config.weights_path

        if path is None:
            return f"{MODEL_PATH_ENV_VAR} is not set."

        try:
            exists = path.exists()
        except (OSError, ValueError):
            exists = False

        if not exists:
            return f"{MODEL_PATH_ENV_VAR} does not point to existing weights."

        if self._loader is None:
            return "No model loader is installed for the Git Code model."

        return None

    def _ensure_loaded(self) -> LoadedModel:
        if self._loaded is not None:
            return self._loaded

        if self.availability_problem() is not None:
            raise ModelUnavailableError(UNAVAILABLE_MESSAGE)

        try:
            self._loaded = self._loader.load(self.config)
        except ModelUnavailableError:
            raise
        except Exception as error:
            raise ModelUnavailableError(LOAD_FAILED_MESSAGE) from error

        return self._loaded

    def generate(self, prompt: str) -> ModelResponse:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        with self._lock:
            loaded = self._ensure_loaded()
            prompt_ids = loaded.tokenizer.encode(prompt.strip())
            output_ids = loaded.engine.generate_ids(
                prompt_ids,
                self.config.generation,
            )
            content = loaded.tokenizer.decode(output_ids)

        return ModelResponse(
            content=content,
            model_name=self.config.model_name,
            success=bool(content.strip()),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
