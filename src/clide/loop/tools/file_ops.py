from clide.loop.tools.base import BaseTool
from pathlib import Path
import re
import os
import fnmatch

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


_SKIP_DIRS = {
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    ".ruff_cache",
}

class GrepSearchTool(BaseTool):
    name = "grep_search"
    description = (
        "在工作区内用关键词搜索(可选正则)文件内容，返回 path:行号:该行文本。"
        "适合先定位符号、报错、配置项所在位置，再对命中文件调用 read_file。"
        "不要用它读取完整文件。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": (
                    "要搜索的内容。默认按普通文本精确匹配（无需转义，如 def run(）；"
                    "仅当 is_regex=true 时按正则表达式解析（如 TODO|FIXME，特殊字符需转义）。"
                ),
            },
            "path": {
                "type": "string",
                "description": "搜索起点，相对或绝对路径，默认整个工作区",
            },
            "glob": {
                "type": "string",
                "description": "只搜匹配的文件，例如 *.py、*.json",
            },
            "case_insensitive": {
                "type": "boolean",
                "description": "忽略大小写，默认 false",
            },
            "is_regex": {
                "type": "boolean",
                "description": "是否将 query 作为正则表达式解析。默认 false（普通文本匹配，推荐优先使用）",
            },
            "max_results": {
                "type": "integer",
                "description": "最多返回多少条匹配，默认 50，上限 200",
                "minimum": 1,
                "maximum": 200,
            },
        },
        "required": ["query"],
    }

    def __init__(self,workspace_root:Path):
        self.workspace_root = workspace_root

    def run(
        self,
        query: str,
        path: str = "",
        glob: str = "*",
        case_insensitive: bool = False,
        is_regex: bool = False,
        max_results: int = 50,
    ):
        if not query:
            raise ValueError("query 不能为空")
        
        resolved_path = _resolve_path(self.workspace_root, path)
        if not resolved_path.exists():
            raise FileNotFoundError(f"路径 {path} 不存在")
        
        matcher = self._make_matcher(query,case_insensitive,is_regex)
        max_results = min(max(1,max_results),200)
        root = self.workspace_root.resolve()
        hits:list[str]= []

        for file_path in self._iter_files(resolved_path,glob):
            try:
                text = file_path.read_text(encoding="utf-8")
            except (UnicodeDecodeError,OSError):
                continue

            rel = file_path.resolve().relative_to(root).as_posix()
            for line_no,line in enumerate(text.splitlines(),start=1):
                if matcher(line):
                    hits.append(f"{rel}:{line_no}:{line}")
                    if len(hits) >= max_results:
                        header = f"找到 {len(hits)} 条匹配（已截断，最多 {max_results} 条）"
                        return header + "\n" + "\n".join(hits)
                    
        if not hits:
            return f"未找到匹配项:{query!r}"
        return f"找到 {len(hits)} 条匹配\n" + "\n".join(hits)
    
    def _make_matcher(self,query:str,case_insensitive:bool,is_regex:bool):
        if is_regex:
            flags = re.IGNORECASE if case_insensitive else 0
            try:
                regex = re.compile(query,flags)
            except re.error as e:
                raise ValueError(f"无效正则: {query!r} ({e})") from e
            return lambda line: regex.search(line) is not None
        
        if case_insensitive:
            needle = query.lower()
            return lambda line: needle in line.lower()
        return lambda line: query in line
    
    def _iter_files(self,resolved_path:Path,glob:str):
        if resolved_path.is_file():
            yield resolved_path
            return

        pattern = glob.strip() or "*"
        for dirpath,dirnames,filenames in os.walk(resolved_path):
            # 下一层只遍历剩下的目录，
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for filename in filenames:
                if fnmatch.fnmatch(filename,pattern):
                    yield Path(dirpath)/filename


        