from clide.loop.tools.base import BaseTool
from pathlib import Path
import fnmatch
import os
import re
import tempfile

def _resolve_path(workspace_root: Path, raw_path: str) -> Path:
    target = Path(raw_path)
    if not target.is_absolute():
        target = workspace_root/ target
    resolved = target.resolve()
    root_resolved = workspace_root.resolve()

    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"文件路径 {raw_path} 超出工作目录 {workspace_root} 范围")
    return resolved


def _atomic_write(resolved_path: Path, content: str) -> None:
    fd, tmp_name = tempfile.mkstemp(
        prefix=".clide_tmp_",
        suffix=".tmp",
        dir=str(resolved_path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        if resolved_path.exists():
            os.chmod(tmp_name, resolved_path.stat().st_mode)
        os.replace(tmp_name, resolved_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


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


class EditFileTool(BaseTool):
    name = "edit_file"
    description = (
        "对工作区内已存在的 UTF-8 文本文件做精确 Search/Replace，不创建新文件。"
        "old_string 必须与文件内容完全一致（含缩进与换行）。"
        "默认要求 old_string 恰好出现 1 次；多处匹配时请扩大上下文或设 replace_all=true。"
        "new_string 为空字符串表示删除 old_string。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "目标文件路径（相对于工作目录或绝对路径）",
            },
            "old_string": {
                "type": "string",
                "description": "要被替换的原文本，必须与文件内容精确匹配（含缩进与空格），不能为空",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的新文本；空字符串表示删除 old_string",
            },
            "replace_all": {
                "type": "boolean",
                "description": "是否替换所有匹配项。默认 false，此时 old_string 必须恰好出现 1 次",
            },
        },
        "required": ["path", "old_string", "new_string"],
    }

    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root

    def run(
        self,
        path: str,
        old_string: str,
        new_string: str,
        replace_all: bool = False,
    ):
        resolved_path = _resolve_path(self.workspace_root, path)
        if not resolved_path.exists():
            raise FileNotFoundError(f"文件 {path} 不存在")
        if not resolved_path.is_file():
            raise IsADirectoryError(f"路径 {path} 不是文件")

        if old_string == "":
            raise ValueError("old_string 不能为空")

        old = old_string.replace("\r\n", "\n")
        new = new_string.replace("\r\n", "\n")
        if old == new:
            raise ValueError("new_string 与 old_string 相同，未作修改")

        try:
            with resolved_path.open(encoding="utf-8", newline="") as f:
                original = f.read()
        except UnicodeDecodeError:
            raise ValueError(f"文件 {path} 不是 UTF-8 文本（可能是二进制文件）")

        uses_crlf = "\r\n" in original
        text = original.replace("\r\n", "\n")

        count = text.count(old)
        if count == 0:
            preview = old_string if len(old_string) <= 100 else old_string[:100] + "..."
            raise ValueError(
                f"未找到匹配文本，请先调用 read_file 确认内容和缩进: {preview!r}"
            )
        if count > 1 and not replace_all:
            raise ValueError(
                f"共找到 {count} 处匹配，请提供更多上下文使 old_string 唯一，"
                f"或设置 replace_all=true"
            )

        updated = text.replace(old, new) if replace_all else text.replace(old, new, 1)
        if uses_crlf:
            updated = updated.replace("\n", "\r\n")

        _atomic_write(resolved_path, updated)

        rel = resolved_path.resolve().relative_to(self.workspace_root.resolve()).as_posix()
        replaced = count if replace_all else 1
        return f"已修改 {rel}（共替换 {replaced} 处）"


class WriteFileTool(BaseTool):
    name = "write_file"
    description = (
        "在工作区内创建 UTF-8 文本文件，或在 overwrite=true 时整文件覆盖已有文件。"
        "修改已有文件请优先使用 edit_file，仅在新建文件或确需整文件重写时使用 write_file。"
        "缺失的父目录会自动创建。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "目标文件路径（相对于工作目录或绝对路径）",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整 UTF-8 文本内容；允许为空字符串",
            },
            "overwrite": {
                "type": "boolean",
                "description": "目标文件已存在时是否允许覆盖，默认 false",
            },
        },
        "required": ["path", "content"],
    }

    def __init__(self, workspace_root: Path):
        self.workspace_root = workspace_root

    def run(self, path: str, content: str, overwrite: bool = False):
        resolved_path = _resolve_path(self.workspace_root, path)

        existed = False
        if resolved_path.exists():
            if resolved_path.is_dir():
                raise IsADirectoryError(f"路径 {path} 是目录，不能作为文件写入")
            if not overwrite:
                raise FileExistsError(
                    f"文件 {path} 已存在：修改已有文件请优先使用 edit_file，"
                    f"确需覆盖请传 overwrite=true"
                )
            existed = True

        resolved_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(resolved_path, content)

        rel = resolved_path.resolve().relative_to(self.workspace_root.resolve()).as_posix()
        n_lines = len(content.splitlines())
        n_bytes = len(content.encode("utf-8"))
        action = "已覆盖" if existed else "已创建"
        return f"{action} {rel}（共 {n_lines} 行，{n_bytes} 字节）"

        