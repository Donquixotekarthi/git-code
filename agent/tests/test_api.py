import json
import threading
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from agent.api import server as api
from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel
from agent.memory.task_store import TaskStore


@pytest.fixture
def api_server(tmp_path):
    api.store = TaskStore(tmp_path / "api_tasks.db")
    api.agent = AgentOrchestrator(MockModel(), api.store)

    httpd = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        api.GitCodeHandler,
    )

    thread = threading.Thread(
        target=httpd.serve_forever,
        daemon=True,
    )
    thread.start()

    host, port = httpd.server_address
    base_url = f"http://{host}:{port}"

    yield base_url

    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)


def get_json(url):
    with urlopen(url, timeout=3) as response:
        return response.status, json.loads(response.read())


def post_json(url, payload):
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urlopen(request, timeout=3) as response:
        return response.status, json.loads(response.read())


def test_health_endpoint(api_server):
    status, data = get_json(api_server + "/health")

    assert status == 200
    assert data["status"] == "healthy"


def test_submit_task(api_server):
    status, data = post_json(
        api_server + "/tasks",
        {"request": "Explain Python functions"},
    )

    assert status == 201
    assert data["task"]["status"] == "completed"
    assert data["task"]["response"]["success"] is True


def test_task_history(api_server):
    post_json(
        api_server + "/tasks",
        {"request": "Test task history"},
    )

    status, data = get_json(api_server + "/tasks")

    assert status == 200
    assert len(data["tasks"]) == 1


def test_missing_task_returns_404(api_server):
    with pytest.raises(HTTPError) as error:
        get_json(api_server + "/tasks/missing-task")

    assert error.value.code == 404


def test_invalid_task_request_returns_400(api_server):
    with pytest.raises(HTTPError) as error:
        post_json(api_server + "/tasks", {"wrong": "field"})

    assert error.value.code == 400
