from pathlib import Path
import pytest
from clide.loop.tools.file_ops import ReadFileTool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "hello.py").write_text(
        "line1\nline2\nline3\nline4\nline5\n",
        encoding="utf-8",
    )
    (tmp_path / "empty.txt").write_text("", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    return tmp_path


@pytest.fixture
def tool(workspace: Path) -> ReadFileTool:
    return ReadFileTool(workspace)


def test_read_with_offset_and_limit(tool: ReadFileTool):
    out = tool.run(path="hello.py", offset=2, limit=2)
    assert "第 2-3 行 / 共 5 行" in out
    assert "     2|line2" in out
    assert "     3|line3" in out
    assert "line1" not in out
    assert "line4" not in out


def test_default_reads_from_start(tool: ReadFileTool):
    out = tool.run(path="hello.py")
    assert "     1|line1" in out
    assert "     5|line5" in out


def test_missing_file(tool: ReadFileTool):
    with pytest.raises(FileNotFoundError):
        tool.run(path="nope.py")


def test_directory_is_rejected(tool: ReadFileTool):
    with pytest.raises(IsADirectoryError):
        tool.run(path="subdir")


def test_offset_beyond_file(tool: ReadFileTool):
    with pytest.raises(ValueError, match="超出"):
        tool.run(path="hello.py", offset=99)


def test_cannot_escape_workspace(tool: ReadFileTool, tmp_path: Path):
    outside = tmp_path.parent / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="../secret.txt")


def test_empty_file(tool: ReadFileTool):
    out = tool.run(path="empty.txt")
    assert "空文件" in out