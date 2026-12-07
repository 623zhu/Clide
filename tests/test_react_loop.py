# tests/test_react_loop.py
from pathlib import Path
from clide.loop.core.react import ReactLoop
from clide.loop.core.schema import ToolCall, UnifiedMessage
from clide.loop.providers.base import BasellmProvider
from clide.loop.tools.file_ops import ReadFileTool
from clide.loop.tools.registry import ToolRegistry


class ScriptedProvider(BasellmProvider):
    def __init__(self, replies: list[UnifiedMessage]):
        self.replies = list(replies)
        self.calls = 0

    def chat_completion(self, system_prompt, messages, tools):
        self.calls += 1
        return self.replies.pop(0)


def test_stops_when_no_tool_calls():
    provider = ScriptedProvider([
        UnifiedMessage(role="assistant", content="你好"),
    ])
    agent = ReactLoop(provider, ToolRegistry())
    assert agent.run("hi") == "你好"
    assert provider.calls == 1


def test_executes_tool_then_replies(tmp_path: Path):
    (tmp_path / "a.py").write_text("hello\n", encoding="utf-8")
    reg = ToolRegistry()
    reg.register_tool(ReadFileTool(tmp_path))

    provider = ScriptedProvider([
        UnifiedMessage(
            role="assistant",
            tool_calls=[ToolCall(id="1", name="read_file", args={"path": "a.py"})],
        ),
        UnifiedMessage(role="assistant", content="文件里是 hello"),
    ])
    agent = ReactLoop(provider, reg)
    assert agent.run("读 a.py") == "文件里是 hello"
    assert provider.calls == 2
    assert any(m.role == "tool" for m in agent.messages)