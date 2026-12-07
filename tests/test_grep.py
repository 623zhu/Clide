from pathlib import Path
import pytest
from clide.loop.tools.file_ops import GrepSearchTool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "a.py").write_text(
        "class Foo:\n    def run(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "b.txt").write_text("hello Foo\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.py").write_text("Foo = 1\n", encoding="utf-8")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "config").write_text("Foo in git\n", encoding="utf-8")
    return tmp_path


@pytest.fixture
def tool(workspace: Path) -> GrepSearchTool:
    return GrepSearchTool(workspace)


def test_keyword_across_files(tool: GrepSearchTool):
    out = tool.run(query="Foo")
    assert "a.py:1:class Foo:" in out
    assert "b.txt:1:hello Foo" in out
    assert "sub/c.py:1:Foo = 1" in out
    assert ".git" not in out


def test_glob_python_only(tool: GrepSearchTool):
    out = tool.run(query="Foo", glob="*.py")
    assert "a.py:1:" in out
    assert "b.txt" not in out


def test_path_limits_scope(tool: GrepSearchTool):
    out = tool.run(query="Foo", path="sub")
    assert "sub/c.py:1:" in out
    assert "a.py" not in out


def test_literal_parentheses_not_regex(tool: GrepSearchTool):
    out = tool.run(query="def run(")
    assert "a.py:2:" in out


def test_regex_or(tool: GrepSearchTool):
    out = tool.run(query="class|hello", is_regex=True)
    assert "a.py:1:" in out
    assert "b.txt:1:" in out


def test_invalid_regex(tool: GrepSearchTool):
    with pytest.raises(ValueError, match="无效正则"):
        tool.run(query="(", is_regex=True)


def test_empty_query(tool: GrepSearchTool):
    with pytest.raises(ValueError, match="不能为空"):
        tool.run(query="")


def test_case_insensitive(tool: GrepSearchTool):
    out = tool.run(query="foo", case_insensitive=True)
    assert "a.py:1:" in out


def test_no_match(tool: GrepSearchTool):
    out = tool.run(query="NotExistXYZ")
    assert "未找到匹配" in out


def test_max_results_truncates(tool: GrepSearchTool):
    out = tool.run(query="Foo", max_results=1)
    assert "已截断" in out
    assert out.count("Foo") == 1


def test_cannot_escape_workspace(tool: GrepSearchTool):
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(query="Foo", path="../")