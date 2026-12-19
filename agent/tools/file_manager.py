from pathlib import Path


class FileManager:
    def __init__(self, project_root):
        self.root = Path(project_root).resolve()

        if not self.root.is_dir():
            raise ValueError("Project root must be an existing directory.")

    def _safe_path(self, relative_path):
        path = (self.root / relative_path).resolve()

        if not path.is_relative_to(self.root):
            raise PermissionError("Access outside project root is blocked.")

        return path

    def create_file(self, relative_path, content):
        path = self._safe_path(relative_path)

        if path.exists():
            raise FileExistsError("File already exists.")

        if not isinstance(content, str):
            raise TypeError("File content must be text.")

        path.parent.mkdir(parents=True, exist_ok=True)

        with path.open("x", encoding="utf-8") as file:
            file.write(content)

        return path.relative_to(self.root).as_posix()

    def modify_file(self, relative_path, content):
        path = self._safe_path(relative_path)

        if not path.is_file():
            raise FileNotFoundError(relative_path)

        if not isinstance(content, str):
            raise TypeError("File content must be text.")

        path.write_text(content, encoding="utf-8")

        return path.relative_to(self.root).as_posix()
