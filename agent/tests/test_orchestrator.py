import pytest

from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel


def test_task_is_accepted():
    agent = AgentOrchestrator(MockModel())
    task = agent.submit_task("Build a Python calculator")

    assert task.request == "Build a Python calculator"
    assert task.status == "accepted"
    assert task.task_id


def test_empty_task_is_rejected():
    agent = AgentOrchestrator(MockModel())

    with pytest.raises(ValueError):
        agent.submit_task("")


def test_whitespace_is_removed():
    agent = AgentOrchestrator(MockModel())
    task = agent.submit_task("  Hello Git Code  ")

    assert task.request == "Hello Git Code"
