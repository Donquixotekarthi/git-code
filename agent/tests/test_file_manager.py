import pytest

from agent.tools.file_manager import FileManager


def test_create_file(tmp_path):
    manager = FileManager(tmp_path)

    manager.create_file("hello.py", "print('hello')")

    assert (tmp_path / "hello.py").read_text() == "print('hello')"


def test_prevent_overwrite(tmp_path):
    (tmp_path / "hello.py").write_text("original")
    manager = FileManager(tmp_path)

    with pytest.raises(FileExistsError):
        manager.create_file("hello.py", "replacement")

    assert (tmp_path / "hello.py").read_text() == "original"


def test_modify_file(tmp_path):
    (tmp_path / "hello.py").write_text("old")
    manager = FileManager(tmp_path)

    manager.modify_file("hello.py", "new")

    assert (tmp_path / "hello.py").read_text() == "new"


def test_missing_file_rejected(tmp_path):
    manager = FileManager(tmp_path)

    with pytest.raises(FileNotFoundError):
        manager.modify_file("missing.py", "new")


def test_path_traversal_blocked(tmp_path):
    manager = FileManager(tmp_path)

    with pytest.raises(PermissionError):
        manager.create_file("../outside.txt", "blocked")


def test_nested_file_creation(tmp_path):
    manager = FileManager(tmp_path)

    manager.create_file("src/main.py", "print('Git Code')")

    assert (tmp_path / "src/main.py").exists()


def test_invalid_content_rejected(tmp_path):
    manager = FileManager(tmp_path)

    with pytest.raises(TypeError):
        manager.create_file("bad.py", 123)
