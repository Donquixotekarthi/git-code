from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel


def test_agent_processes_request_through_model():
    agent = AgentOrchestrator(MockModel())

    task = agent.process_task("Explain Python functions.")

    assert task.status == "completed"
    assert task.response is not None
    assert task.response.success is True
    assert "Python functions" in task.response.content


def test_agent_preserves_unique_task_ids():
    agent = AgentOrchestrator(MockModel())

    first = agent.process_task("First request")
    second = agent.process_task("Second request")

    assert first.task_id != second.task_id
