from clide.loop.tools.base import BaseTool
from clide.loop.core.schema import ToolCall, ToolDef, ToolResult


class ToolRegistry:
    def __init__(self):
        self._tools:dict[str,BaseTool] = {}

    def register_tool(self,tool:BaseTool):
        if tool.name in self._tools:
            raise ValueError(f"Tool {tool.name} already registered")
        self._tools[tool.name] = tool

    def get_tools(self)->list[ToolDef]:
        return [tool.to_tool_def() for tool in self._tools.values()]
    
    def execute(self,tc:ToolCall)->ToolResult:
        tool = self._tools.get(tc.name)
        if not tool:
            return ToolResult(
                tool_call_id=tc.id,
                name=tc.name,
                content=f"Tool {tc.name} not found",
                is_error=True,
            )

        if "__raw_invalid_json__" in tc.args:
            return ToolResult(
                tool_call_id=tc.id,
                name=tc.name,
                content=f"Invalid JSON arguments for tool {tc.name}. Please fix the JSON format and retry.",
                is_error=True,
            )
            
        try:
            result = tool.run(**tc.args)
            return ToolResult(
                tool_call_id = tc.id,
                name=tc.name,
                content = str(result),
                is_error=False,
            )
        except Exception as e:
            return ToolResult(
                tool_call_id=tc.id,
                name=tc.name,
                content=f"Tool {tc.name} failed: {e}",
                is_error=True,
            )

