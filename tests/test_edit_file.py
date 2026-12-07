from pathlib import Path
import pytest
from clide.loop.tools.file_ops import EditFileTool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "hello.py").write_text(
        "class Foo:\n    def run(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "dup.py").write_text("x = 1\nx = 1\n", encoding="utf-8")
    (tmp_path / "subdir").mkdir()
    return tmp_path


@pytest.fixture
def tool(workspace: Path) -> EditFileTool:
    return EditFileTool(workspace)


def test_single_multiline_replace(tool: EditFileTool, workspace: Path):
    out = tool.run(
        path="hello.py",
        old_string="    def run(self):\n        pass",
        new_string="    def run(self):\n        return 1",
    )
    assert out == "已修改 hello.py（共替换 1 处）"
    assert workspace.joinpath("hello.py").read_text(encoding="utf-8") == (
        "class Foo:\n    def run(self):\n        return 1\n"
    )


def test_empty_new_string_deletes(tool: EditFileTool, workspace: Path):
    out = tool.run(path="hello.py", old_string="class Foo:\n", new_string="")
    assert "共替换 1 处" in out
    text = workspace.joinpath("hello.py").read_text(encoding="utf-8")
    assert "class Foo" not in text
    assert "def run" in text


def test_multiple_matches_without_replace_all(tool: EditFileTool):
    with pytest.raises(ValueError, match="共找到 2 处匹配"):
        tool.run(path="dup.py", old_string="x = 1", new_string="x = 2")


def test_replace_all(tool: EditFileTool, workspace: Path):
    out = tool.run(
        path="dup.py",
        old_string="x = 1",
        new_string="x = 2",
        replace_all=True,
    )
    assert out == "已修改 dup.py（共替换 2 处）"
    assert workspace.joinpath("dup.py").read_text(encoding="utf-8") == "x = 2\nx = 2\n"


def test_old_string_not_found(tool: EditFileTool):
    with pytest.raises(ValueError, match="未找到匹配文本"):
        tool.run(path="hello.py", old_string="does_not_exist", new_string="x")


def test_empty_old_string(tool: EditFileTool):
    with pytest.raises(ValueError, match="old_string 不能为空"):
        tool.run(path="hello.py", old_string="", new_string="x")


def test_old_equals_new(tool: EditFileTool):
    with pytest.raises(ValueError, match="未作修改"):
        tool.run(path="hello.py", old_string="pass", new_string="pass")


def test_preserves_crlf(tool: EditFileTool, workspace: Path):
    workspace.joinpath("win.txt").write_bytes(b"foo\r\nbar\r\nbaz\r\n")
    out = tool.run(path="win.txt", old_string="foo\nbar", new_string="FOO\nBAR")
    assert "共替换 1 处" in out
    assert workspace.joinpath("win.txt").read_bytes() == b"FOO\r\nBAR\r\nbaz\r\n"


def test_missing_file(tool: EditFileTool):
    with pytest.raises(FileNotFoundError):
        tool.run(path="nope.py", old_string="a", new_string="b")


def test_directory_is_rejected(tool: EditFileTool):
    with pytest.raises(IsADirectoryError):
        tool.run(path="subdir", old_string="a", new_string="b")


def test_cannot_escape_workspace(tool: EditFileTool, tmp_path: Path):
    outside = tmp_path.parent / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="../secret.txt", old_string="nope", new_string="yes")


def test_non_utf8_file(tool: EditFileTool, workspace: Path):
    workspace.joinpath("bin.txt").write_bytes(b"\xff\xfe hello")
    with pytest.raises(ValueError, match="UTF-8"):
        tool.run(path="bin.txt", old_string="hello", new_string="hi")
