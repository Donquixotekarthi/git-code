import pytest

from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import (
    MockModel,
    ModelInterface,
    ModelResponse,
)
from agent.memory.task_store import TaskStore
from agent.providers.errors import ModelGenerationError


class StubModel(ModelInterface):
    def __init__(self, response=None, error=None, name="stub-model"):
        self.response = response
        self.error = error
        self.name = name
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)

        if self.error:
            raise self.error

        if self.response is not None:
            return self.response

        return ModelResponse(
            content="stub answer",
            model_name=self.name,
            success=True,
            created_at="2026-01-01T00:00:00+00:00",
        )


def unsuccessful(content="partial detail"):
    return ModelResponse(
        content=content,
        model_name="stub-model",
        success=False,
        created_at="2026-01-01T00:00:00+00:00",
    )


@pytest.fixture
def store(tmp_path):
    return TaskStore(tmp_path / "tasks.db")


def test_mock_model_task_completes_and_is_saved(store):
    task = AgentOrchestrator(MockModel(), store).process_task("Explain loops")

    assert task.status == "completed"
    assert task.response.model_name == "git-code-mock-v0.1"

    row = store.get_task(task.task_id)
    assert row["status"] == "completed"
    assert row["response_success"] == 1
    assert row["model_name"] == "git-code-mock-v0.1"


def test_task_works_without_a_store():
    task = AgentOrchestrator(MockModel()).process_task("Explain loops")

    assert task.status == "completed"


def test_any_provider_can_be_injected(store):
    model = StubModel(name="injected")
    agent = AgentOrchestrator(model, store)

    task = agent.process_task("  hello  ")

    assert agent.model is model
    assert model.prompts == ["hello"]
    assert task.response.model_name == "injected"
    assert store.get_task(task.task_id)["model_name"] == "injected"


def test_provider_exception_marks_task_failed_and_reraises(store):
    agent = AgentOrchestrator(StubModel(error=RuntimeError("boom")), store)

    with pytest.raises(RuntimeError):
        agent.process_task("hello")

    rows = store.list_tasks()
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["response_content"] is None


def test_unsuccessful_response_fails_the_task(store):
    agent = AgentOrchestrator(StubModel(response=unsuccessful()), store)

    with pytest.raises(ModelGenerationError) as error:
        agent.process_task("hello")

    row = store.get_task(error.value.task_id)
    assert row["status"] == "failed"
    assert row["response_content"] == "partial detail"
    assert row["response_success"] == 0
    assert row["model_name"] == "stub-model"


def test_unsuccessful_response_without_store_still_raises():
    agent = AgentOrchestrator(StubModel(response=unsuccessful()))

    with pytest.raises(ModelGenerationError):
        agent.process_task("hello")


def test_missing_response_object_fails_the_task(tmp_path):
    class NoneModel(ModelInterface):
        def generate(self, prompt):
            return None

    store = TaskStore(tmp_path / "none.db")

    with pytest.raises(ModelGenerationError) as error:
        AgentOrchestrator(NoneModel(), store).process_task("hello")

    row = store.get_task(error.value.task_id)
    assert row["status"] == "failed"
    assert row["response_content"] is None
