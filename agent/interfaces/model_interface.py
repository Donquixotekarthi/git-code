from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class ModelResponse:
    content: str
    model_name: str
    success: bool
    created_at: str


class ModelInterface(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> ModelResponse:
        raise NotImplementedError


class MockModel(ModelInterface):
    def generate(self, prompt: str) -> ModelResponse:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        return ModelResponse(
            content="Git Code Mock Model received your request: " + prompt.strip(),
            model_name="git-code-mock-v0.1",
            success=True,
            created_at=datetime.now(timezone.utc).isoformat(),
        )


if __name__ == "__main__":
    print(MockModel().generate("Explain Python functions."))
