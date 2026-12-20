from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from agent.interfaces.model_interface import (
    ModelInterface,
    ModelResponse,
)
from agent.providers.errors import ModelGenerationError


@dataclass
class Task:
    task_id: str
    request: str
    status: str
    created_at: str
    response: ModelResponse | None = None


class AgentOrchestrator:
    def __init__(self, model: ModelInterface, task_store=None):
        self.model = model
        self.task_store = task_store

    def submit_task(self, request: str) -> Task:
        if not isinstance(request, str) or not request.strip():
            raise ValueError("Task request cannot be empty.")

        return Task(
            task_id=str(uuid4()),
            request=request.strip(),
            status="accepted",
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def process_task(self, request: str) -> Task:
        task = self.submit_task(request)
        task.status = "processing"

        try:
            response = self.model.generate(task.request)
        except Exception:
            task.status = "failed"
            if self.task_store:
                self.task_store.save_task(task)
            raise

        task.response = response
        succeeded = bool(getattr(response, "success", False))
        task.status = "completed" if succeeded else "failed"

        if self.task_store:
            self.task_store.save_task(task)

        if not succeeded:
            raise ModelGenerationError(task.task_id)

        return task


if __name__ == "__main__":
    from agent.interfaces.model_interface import MockModel
    from agent.memory.task_store import TaskStore

    store = TaskStore()
    agent = AgentOrchestrator(MockModel(), store)
    task = agent.process_task("Explain Python functions.")

    print("Task ID:", task.task_id)
    print("Status:", task.status)
    print("Saved:", store.get_task(task.task_id) is not None)
