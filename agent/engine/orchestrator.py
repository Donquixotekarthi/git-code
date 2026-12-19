from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from agent.interfaces.model_interface import (
    ModelInterface,
    ModelResponse,
)


@dataclass
class Task:
    task_id: str
    request: str
    status: str
    created_at: str
    response: ModelResponse | None = None


class AgentOrchestrator:
    def __init__(self, model: ModelInterface):
        self.model = model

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
            task.response = self.model.generate(task.request)
            task.status = "completed"
        except Exception:
            task.status = "failed"
            raise

        return task


if __name__ == "__main__":
    from agent.interfaces.model_interface import MockModel

    agent = AgentOrchestrator(MockModel())
    task = agent.process_task("Explain Python functions.")

    print("Task ID:", task.task_id)
    print("Status:", task.status)
    print("Model:", task.response.model_name)
    print("Response:", task.response.content)
