import json
import threading
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from agent.api import server as api
from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_components import ModelConfig
from agent.interfaces.model_interface import (
    MockModel,
    ModelInterface,
    ModelResponse,
)
from agent.memory.task_store import TaskStore
from agent.providers.errors import UnknownProviderError
from agent.providers.gitcode import UNAVAILABLE_MESSAGE, GitCodeModelProvider


class StubModel(ModelInterface):
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def generate(self, prompt):
        if self.error:
            raise self.error

        return self.response


@pytest.fixture
def serve(tmp_path, monkeypatch):
    running = []

    def start(model):
        monkeypatch.setattr(api, "store", TaskStore(tmp_path / "tasks.db"))
        monkeypatch.setattr(api, "agent", AgentOrchestrator(model, api.store))

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), api.GitCodeHandler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        running.append((httpd, thread))

        host, port = httpd.server_address
        return f"http://{host}:{port}"

    yield start

    for httpd, thread in running:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def call(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="GET" if payload is None else "POST",
    )

    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read())
    except HTTPError as error:
        return error.code, json.loads(error.read())


def test_health_contract(serve):
    status, data = call(serve(MockModel()) + "/health")

    assert status == 200
    assert set(data) == {"status", "service", "version"}


def test_post_task_contract_with_mock(serve):
    status, data = call(serve(MockModel()) + "/tasks", {"request": "Hi"})

    assert status == 201
    assert set(data) == {"task"}
    assert set(data["task"]) == {
        "task_id", "request", "status", "created_at", "response",
    }
    assert set(data["task"]["response"]) == {
        "content", "model_name", "success", "created_at",
    }
    assert data["task"]["status"] == "completed"
    assert data["task"]["response"]["model_name"] == "git-code-mock-v0.1"


def test_task_history_contract_with_mock(serve):
    base = serve(MockModel())
    _, created = call(base + "/tasks", {"request": "Hi"})
    task_id = created["task"]["task_id"]

    status, data = call(base + "/tasks")
    assert status == 200
    assert set(data) == {"tasks"}
    assert set(data["tasks"][0]) == {
        "task_id", "request", "status", "created_at", "response_content",
        "model_name", "response_success", "response_created_at",
    }

    status, data = call(base + "/tasks/" + task_id)
    assert status == 200
    assert data["task"]["task_id"] == task_id


def test_missing_weights_return_503_and_save_failed_task(serve):
    base = serve(GitCodeModelProvider(ModelConfig()))

    status, data = call(base + "/tasks", {"request": "Explain Python"})

    assert status == 503
    assert data == {"error": UNAVAILABLE_MESSAGE}

    _, history = call(base + "/tasks")
    assert len(history["tasks"]) == 1
    assert history["tasks"][0]["status"] == "failed"
    assert history["tasks"][0]["response_content"] is None


def test_503_does_not_expose_configured_path(serve, tmp_path):
    secret = tmp_path / "private-weights-dir"
    provider = GitCodeModelProvider(ModelConfig(weights_path=secret))

    status, data = call(serve(provider) + "/tasks", {"request": "Hi"})

    assert status == 503
    assert "private-weights-dir" not in json.dumps(data)


def test_loader_failure_returns_503_without_details(serve, tmp_path):
    class BrokenLoader:
        def load(self, config):
            raise RuntimeError("/secret/location exploded")

    provider = GitCodeModelProvider(
        ModelConfig(weights_path=tmp_path),
        BrokenLoader(),
    )

    status, data = call(serve(provider) + "/tasks", {"request": "Hi"})

    assert status == 503
    assert "secret" not in json.dumps(data)


def test_health_still_works_when_model_is_unavailable(serve):
    base = serve(GitCodeModelProvider(ModelConfig()))

    status, data = call(base + "/health")

    assert status == 200
    assert data["status"] == "healthy"


def test_unsuccessful_response_returns_error_and_saves_failed_task(serve):
    response = ModelResponse(
        content="partial detail",
        model_name="stub-model",
        success=False,
        created_at="2026-01-01T00:00:00+00:00",
    )
    base = serve(StubModel(response=response))

    status, data = call(base + "/tasks", {"request": "Hi"})

    assert status == 500
    assert set(data) == {"error", "task_id"}

    status, saved = call(base + "/tasks/" + data["task_id"])
    assert status == 200
    assert saved["task"]["status"] == "failed"
    assert saved["task"]["response_content"] == "partial detail"
    assert saved["task"]["response_success"] == 0


def test_unexpected_exception_is_still_a_generic_500(serve):
    base = serve(StubModel(error=RuntimeError("secret internals")))

    status, data = call(base + "/tasks", {"request": "Hi"})

    assert status == 500
    assert data == {"error": "Task processing failed"}


def test_configure_agent_selects_provider_from_env(monkeypatch):
    monkeypatch.setattr(api, "agent", api.agent)

    provider = api.configure_agent({"GITCODE_PROVIDER": "gitcode"})
    assert isinstance(provider, GitCodeModelProvider)
    assert api.agent.model is provider
    assert api.agent.task_store is api.store

    provider = api.configure_agent({})
    assert isinstance(provider, MockModel)
    assert api.agent.model is provider


def test_configure_agent_rejects_unknown_provider(monkeypatch):
    monkeypatch.setattr(api, "agent", api.agent)
    before = api.agent

    with pytest.raises(UnknownProviderError):
        api.configure_agent({"GITCODE_PROVIDER": "nope"})

    assert api.agent is before


def test_main_exits_with_clear_message_for_unknown_provider(monkeypatch):
    monkeypatch.setattr(api, "agent", api.agent)
    monkeypatch.setenv("GITCODE_PROVIDER", "nope")

    with pytest.raises(SystemExit) as error:
        api.main()

    assert "Unknown provider" in str(error.value)


def test_main_starts_and_warns_when_weights_are_missing(monkeypatch, capsys):
    class FakeServer:
        def __init__(self, address, handler):
            pass

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    monkeypatch.setattr(api, "agent", api.agent)
    monkeypatch.setattr(api, "ThreadingHTTPServer", FakeServer)
    monkeypatch.setenv("GITCODE_PROVIDER", "gitcode")
    monkeypatch.delenv("GITCODE_MODEL_PATH", raising=False)

    api.main()

    output = capsys.readouterr().out
    assert "GitCodeModelProvider" in output
    assert "WARNING" in output
    assert "503" in output
