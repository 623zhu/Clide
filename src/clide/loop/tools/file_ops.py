from clide.loop.tools.base import BaseTool
from pathlib import Path

def _resolve_path(workspace_root: Path, raw_path: str) -> Path:
    target = Path(raw_path)
    if not target.is_absolute():
        target = workspace_root/ target
    resolved = target.resolve()
    root_resolved = workspace_root.resolve()

    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"文件路径 {raw_path} 超出工作目录 {workspace_root} 范围")
    return resolved

class ReadFileTool(BaseTool):
    name = "read_file"
    description = (
        "读取工作区内指定文本文件的内容，输出自带行号。"
        "大文件请通过 offset 和 limit 分段读取，避免单次读取过多行。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件路径（相对于工作目录或绝对路径）",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（从 1 开始），默认为 1",
                "minimum": 1,
            },
            "limit": {
                "type": "integer",
                "description": "最多读取的行数，默认 200，单次上限 500",
                "minimum": 1,
                "maximum": 500,
            },
        },
        "required": ["path"],
    }

    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root

    def run(self, path: str, offset: int = 1, limit: int = 200):
        resolved_path = _resolve_path(self.workspace_root, path)

        if not resolved_path.exists():
            raise FileNotFoundError(f"文件 {path} 不存在")
        if not resolved_path.is_file():
            raise IsADirectoryError(f"路径 {path} 不是文件")
        
        offset = max(1,offset)
        limit = min(max(1,limit),500)

        try:
            text = resolved_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ValueError(f"文件 {path} 编码错误,无法以 UTF-8 读取文件")
        
        lines = text.splitlines()
        total_lines = len(lines)
        if total_lines == 0:
            return f"f(空文件){resolved_path.name}"
        
        start = offset -1
        if start >=total_lines:
            raise ValueError(f"offset={offset} 超出文件总行数 {total_lines}") 
        
        end = min(start + limit,total_lines)
        numbered = [
            f"{i+1:>6}|{lines[i]}"
            for i in range(start,end)
        ]
        header = f"{resolved_path.name}  第 {start + 1}-{end} 行 / 共 {total_lines} 行"
        return header + "\n" + "\n".join(numbered)



