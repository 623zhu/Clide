# tests/test_registry.py
from pathlib import Path
from clide.loop.core.schema import ToolCall
from clide.loop.tools.file_ops import ReadFileTool
from clide.loop.tools.registry import ToolRegistry


def test_execute_success(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    reg = ToolRegistry()
    reg.register_tool(ReadFileTool(tmp_path))

    names = [t.name for t in reg.get_tools()]
    assert names == ["read_file"]

    result = reg.execute(ToolCall(
        id="c1",
        name="read_file",
        args={"path": "a.py", "offset": 1, "limit": 10},
    ))
    assert result.is_error is False
    assert result.tool_call_id == "c1"
    assert "     1|x = 1" in result.content


def test_unknown_tool_is_error():
    result = ToolRegistry().execute(
        ToolCall(id="c2", name="no_such", args={})
    )
    assert result.is_error is True
    assert "not found" in result.content


def test_tool_exception_becomes_error_result(tmp_path: Path):
    reg = ToolRegistry()
    reg.register_tool(ReadFileTool(tmp_path))
    result = reg.execute(ToolCall(
        id="c3",
        name="read_file",
        args={"path": "missing.py"},
    ))
    assert result.is_error is True
    assert "failed" in result.content