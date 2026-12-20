import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from agent.engine.orchestrator import AgentOrchestrator
from agent.interfaces.model_interface import MockModel
from agent.memory.task_store import TaskStore
from agent.providers.errors import (
    ModelGenerationError,
    ModelUnavailableError,
    UnknownProviderError,
)
from agent.providers.gitcode import GitCodeModelProvider
from agent.providers.registry import create_provider


store = TaskStore()
agent = AgentOrchestrator(MockModel(), store)


def task_to_dict(task):
    return {
        "task_id": task.task_id,
        "request": task.request,
        "status": task.status,
        "created_at": task.created_at,
        "response": {
            "content": task.response.content,
            "model_name": task.response.model_name,
            "success": task.response.success,
            "created_at": task.response.created_at,
        } if task.response else None,
    }


def configure_agent(env=None):
    """Select the model provider (GITCODE_PROVIDER) and rebuild `agent`."""
    global agent

    provider = create_provider(env=env)
    agent = AgentOrchestrator(provider, store)
    return provider


class GitCodeHandler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/health":
            return self.send_json(200, {
                "status": "healthy",
                "service": "Git Code API",
                "version": "0.1",
            })

        if path == "/tasks":
            return self.send_json(200, {
                "tasks": store.list_tasks()
            })

        if path.startswith("/tasks/"):
            task_id = path.removeprefix("/tasks/")
            task = store.get_task(task_id)

            if task is None:
                return self.send_json(404, {
                    "error": "Task not found"
                })

            return self.send_json(200, {"task": task})

        return self.send_json(404, {"error": "Endpoint not found"})

    def do_POST(self):
        if urlparse(self.path).path != "/tasks":
            return self.send_json(404, {
                "error": "Endpoint not found"
            })

        try:
            length = int(self.headers.get("Content-Length", "0"))

            if length < 1 or length > 65536:
                return self.send_json(400, {
                    "error": "Request body must be between 1 and 65536 bytes"
                })

            payload = json.loads(self.rfile.read(length))

            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object")

            request = payload.get("request")

            if not isinstance(request, str) or not request.strip():
                raise ValueError("A non-empty request is required")

        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return self.send_json(400, {
                "error": "Invalid request JSON or missing request"
            })

        try:
            task = agent.process_task(request)
            return self.send_json(201, {
                "task": task_to_dict(task)
            })
        except ModelUnavailableError as error:
            print("[Git Code API] Model unavailable:", error.__cause__ or error)
            return self.send_json(503, {
                "error": str(error)
            })
        except ModelGenerationError as error:
            return self.send_json(500, {
                "error": str(error),
                "task_id": error.task_id,
            })
        except Exception:
            return self.send_json(500, {
                "error": "Task processing failed"
            })

    def log_message(self, format, *args):
        print("[Git Code API]", format % args)


def main():
    host = "127.0.0.1"
    port = 8765

    try:
        provider = configure_agent()
    except UnknownProviderError as error:
        raise SystemExit(f"Git Code API: {error}")

    print("Model provider:", type(provider).__name__)

    if isinstance(provider, GitCodeModelProvider):
        problem = provider.availability_problem()

        if problem:
            print(f"WARNING: {problem} Task requests will return HTTP 503.")

    server = ThreadingHTTPServer(
        (host, port),
        GitCodeHandler,
    )

    print(f"Git Code API running at http://{host}:{port}")
    print("Press CTRL+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Git Code API...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
