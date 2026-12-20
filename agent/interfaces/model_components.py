"""Contracts for the parts of a locally run Git Code model.

These are intentionally small. They describe what the future original
transformer needs to plug in (tokenizer, inference engine, loader, config)
and carry no ML dependencies.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, Sequence, runtime_checkable


@dataclass(frozen=True)
class GenerationConfig:
    max_new_tokens: int = 256
    temperature: float = 0.2
    stop_token_ids: tuple[int, ...] = ()

    def __post_init__(self):
        if not isinstance(self.max_new_tokens, int) or self.max_new_tokens < 1:
            raise ValueError("max_new_tokens must be a positive integer.")

        if self.temperature < 0:
            raise ValueError("temperature cannot be negative.")


@dataclass(frozen=True)
class ModelConfig:
    model_name: str = "git-code"
    weights_path: Path | None = None
    tokenizer_path: Path | None = None
    generation: GenerationConfig = field(default_factory=GenerationConfig)


@runtime_checkable
class Tokenizer(Protocol):
    @property
    def vocab_size(self) -> int: ...

    def encode(self, text: str) -> list[int]: ...

    def decode(self, token_ids: Sequence[int]) -> str: ...


@runtime_checkable
class InferenceEngine(Protocol):
    def generate_ids(
        self,
        prompt_ids: Sequence[int],
        config: GenerationConfig,
    ) -> list[int]:
        """Return only the newly generated token ids, not the prompt."""
        ...


@dataclass
class LoadedModel:
    tokenizer: Tokenizer
    engine: InferenceEngine


@runtime_checkable
class ModelLoader(Protocol):
    def load(self, config: ModelConfig) -> LoadedModel: ...
