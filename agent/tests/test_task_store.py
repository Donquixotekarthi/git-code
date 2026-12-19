from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel
from agent.memory.task_store import TaskStore


def test_save_and_retrieve_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = AgentOrchestrator(MockModel()).process_task(
        "Build a calculator"
    )

    store.save_task(task)
    saved = store.get_task(task.task_id)

    assert saved is not None
    assert saved["request"] == "Build a calculator"
    assert saved["status"] == "completed"
    assert saved["model_name"] == "git-code-mock-v0.1"


def test_list_tasks(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    agent = AgentOrchestrator(MockModel())

    first = agent.process_task("First task")
    second = agent.process_task("Second task")

    store.save_task(first)
    store.save_task(second)

    assert len(store.list_tasks()) == 2


def test_missing_task_returns_none(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")

    assert store.get_task("missing-id") is None


def test_invalid_limit_is_rejected(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")

    try:
        store.list_tasks(0)
        assert False, "Expected ValueError"
    except ValueError:
        pass


def test_orchestrator_automatically_saves_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    agent = AgentOrchestrator(MockModel(), store)

    task = agent.process_task("Remember this task")

    saved = store.get_task(task.task_id)
    assert saved is not None
    assert saved["status"] == "completed"
    assert saved["request"] == "Remember this task"
