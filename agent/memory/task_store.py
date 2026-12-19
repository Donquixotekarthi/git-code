import sqlite3
from pathlib import Path


class TaskStore:
    def __init__(self, db_path=None):
        if db_path is None:
            db_path = Path.home() / ".git-code" / "task_history.sqlite3"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _initialize(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    response_content TEXT,
                    model_name TEXT,
                    response_success INTEGER,
                    response_created_at TEXT
                )
            """)

    def save_task(self, task):
        response = task.response

        with self._connect() as connection:
            connection.execute("""
                INSERT OR REPLACE INTO tasks (
                    task_id, request, status, created_at,
                    response_content, model_name,
                    response_success, response_created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task.task_id,
                task.request,
                task.status,
                task.created_at,
                response.content if response else None,
                response.model_name if response else None,
                int(response.success) if response else None,
                response.created_at if response else None,
            ))

    def get_task(self, task_id):
        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?",
                (task_id,)
            ).fetchone()

        return dict(row) if row else None

    def list_tasks(self, limit=50):
        if not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit must be a positive integer.")

        with self._connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT * FROM tasks
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
            """, (limit,)).fetchall()

        return [dict(row) for row in rows]
