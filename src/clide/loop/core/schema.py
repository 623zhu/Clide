from dataclasses import dataclass,field
from typing import Any,Literal


@dataclass
class ToolDef:
    name: str
    description: str
    parameters: dict[str, Any]  

@dataclass
class ToolCall:
    id:str
    name:str
    args:dict[str,Any]

@dataclass
class ToolResult:
    tool_call_id: str
    name:str
    content:str
    is_error:bool = False

@dataclass
class UnifiedMessage:
    role:Literal["user","assistant","tool"]
    content:str=""
    tool_calls:list[ToolCall] = field(default_factory=list)
    tool_results:list[ToolResult] = field(default_factory=list)
