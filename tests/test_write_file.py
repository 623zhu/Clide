from pathlib import Path
import pytest
from clide.loop.tools.file_ops import WriteFileTool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "existing.py").write_text("old = 1\n", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    return tmp_path


@pytest.fixture
def tool(workspace: Path) -> WriteFileTool:
    return WriteFileTool(workspace)


def test_create_new_file(tool: WriteFileTool, workspace: Path):
    content = "print('hi')\n"
    out = tool.run(path="hello.py", content=content)
    assert out == "已创建 hello.py（共 1 行，12 字节）"
    assert workspace.joinpath("hello.py").read_text(encoding="utf-8") == content


def test_creates_nested_parents(tool: WriteFileTool, workspace: Path):
    out = tool.run(path="a/b/c.py", content="x = 1\n")
    assert out == "已创建 a/b/c.py（共 1 行，6 字节）"
    assert workspace.joinpath("a/b/c.py").read_text(encoding="utf-8") == "x = 1\n"


def test_create_empty_file(tool: WriteFileTool, workspace: Path):
    out = tool.run(path="__init__.py", content="")
    assert out == "已创建 __init__.py（共 0 行，0 字节）"
    assert workspace.joinpath("__init__.py").read_text(encoding="utf-8") == ""


def test_exists_without_overwrite(tool: WriteFileTool, workspace: Path):
    with pytest.raises(FileExistsError, match="edit_file"):
        tool.run(path="existing.py", content="new = 2\n")
    assert workspace.joinpath("existing.py").read_text(encoding="utf-8") == "old = 1\n"


def test_overwrite_existing(tool: WriteFileTool, workspace: Path):
    out = tool.run(path="existing.py", content="new = 2\n", overwrite=True)
    assert out == "已覆盖 existing.py（共 1 行，8 字节）"
    assert workspace.joinpath("existing.py").read_text(encoding="utf-8") == "new = 2\n"


def test_directory_is_rejected(tool: WriteFileTool):
    with pytest.raises(IsADirectoryError):
        tool.run(path="subdir", content="x")


def test_workspace_root_is_rejected(tool: WriteFileTool):
    with pytest.raises(IsADirectoryError):
        tool.run(path=".", content="x")


def test_cannot_escape_workspace(tool: WriteFileTool, tmp_path: Path):
    outside = tmp_path.parent / "outside.txt"
    nested = tmp_path.parent / "foo" / "bar.txt"
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="../outside.txt", content="x")
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="../foo/bar.txt", content="x")
    assert not outside.exists()
    assert not nested.exists()
    assert not nested.parent.exists()
