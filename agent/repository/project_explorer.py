from pathlib import Path


class ProjectExplorer:
    IGNORED_DIRS = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".gradle",
        "build",
        "dist",
    }

    def __init__(self, project_root):
        self.root = Path(project_root).resolve()

        if not self.root.is_dir():
            raise ValueError("Project root must be an existing directory.")

    def _safe_path(self, relative_path):
        candidate = (self.root / relative_path).resolve()

        if not candidate.is_relative_to(self.root):
            raise PermissionError("Access outside project root is blocked.")

        return candidate

    def list_files(self):
        results = []

        for path in self.root.rglob("*"):
            if any(part in self.IGNORED_DIRS for part in path.parts):
                continue

            if path.is_file():
                relative = path.relative_to(self.root)
                if not any(part.startswith(".") for part in relative.parts):
                    results.append(relative.as_posix())

        return sorted(results)

    def read_file(self, relative_path):
        path = self._safe_path(relative_path)

        if not path.is_file():
            raise FileNotFoundError(relative_path)

        return path.read_text(encoding="utf-8")

    def search_files(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")

        needle = query.casefold()

        return [
            path for path in self.list_files()
            if needle in path.casefold()
        ]
