import json
import pytest

from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel
from agent.evaluation.evaluator import AgentEvaluator


def make_evaluator():
    return AgentEvaluator(AgentOrchestrator(MockModel()))


def test_successful_evaluation():
    report = make_evaluator().evaluate([
        {
            "prompt": "Explain Python functions",
            "expected_contains": "Python functions",
        }
    ])

    assert report["total_cases"] == 1
    assert report["passed"] == 1
    assert report["failed"] == 0
    assert report["success_rate"] == 100.0


def test_failed_expectation_is_recorded():
    report = make_evaluator().evaluate([
        {
            "prompt": "Explain Python functions",
            "expected_contains": "JavaScript",
        }
    ])

    assert report["passed"] == 0
    assert report["failed"] == 1
    assert report["success_rate"] == 0.0


def test_multiple_cases_are_evaluated():
    report = make_evaluator().evaluate([
        {"prompt": "First task", "expected_contains": "First task"},
        {"prompt": "Second task", "expected_contains": "Second task"},
    ])

    assert report["total_cases"] == 2
    assert report["passed"] == 2


def test_empty_case_list():
    report = make_evaluator().evaluate([])

    assert report["total_cases"] == 0
    assert report["success_rate"] == 0.0


def test_invalid_cases_are_rejected():
    with pytest.raises(TypeError):
        make_evaluator().evaluate("not a list")


def test_report_is_saved_as_json(tmp_path):
    evaluator = make_evaluator()
    report = evaluator.evaluate([
        {"prompt": "Test task", "expected_contains": "Test task"}
    ])

    destination = tmp_path / "reports" / "evaluation.json"
    saved_path = evaluator.save_report(report, destination)

    loaded = json.loads(saved_path.read_text(encoding="utf-8"))

    assert loaded["passed"] == 1
    assert loaded["total_cases"] == 1
