import pytest

from agent.repository.project_explorer import ProjectExplorer


def test_list_project_files(tmp_path):
    (tmp_path / "main.py").write_text("print('hello')")
    explorer = ProjectExplorer(tmp_path)

    assert "main.py" in explorer.list_files()


def test_read_project_file(tmp_path):
    (tmp_path / "main.py").write_text("print('Git Code')")
    explorer = ProjectExplorer(tmp_path)

    assert explorer.read_file("main.py") == "print('Git Code')"


def test_search_project_files(tmp_path):
    (tmp_path / "agent.py").write_text("")
    (tmp_path / "notes.txt").write_text("")
    explorer = ProjectExplorer(tmp_path)

    assert explorer.search_files("agent") == ["agent.py"]


def test_path_traversal_is_blocked(tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("private")
    explorer = ProjectExplorer(tmp_path)

    with pytest.raises(PermissionError):
        explorer.read_file("../outside.txt")


def test_missing_file_is_rejected(tmp_path):
    explorer = ProjectExplorer(tmp_path)

    with pytest.raises(FileNotFoundError):
        explorer.read_file("missing.py")


def test_empty_search_is_rejected(tmp_path):
    explorer = ProjectExplorer(tmp_path)

    with pytest.raises(ValueError):
        explorer.search_files("   ")
