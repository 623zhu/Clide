# 工具约束

所有文件路径经 `_resolve_path` 解析，必须落在工作区内（等于根目录或其子孙），否则 `ValueError`。`run()` 参数名必须与 Schema 一致。

当前工具：`read_file`、`grep_search`（只读），`edit_file`（改已有文件），`write_file`（新建或显式整文件覆盖）。

---

## 公共

| 约束 | 规则 |
|---|---|
| 工作区 | 启动时 `Path.cwd()`，不可逃出 |
| 编码 | UTF-8。非 UTF-8：`read_file` / `edit_file` 报错，`grep_search` 跳过 |
| 路径类型 | `read_file` / `edit_file` 只接受已存在的文件；`write_file` 目标不能是已存在的目录；目录 → `IsADirectoryError` |

grep 遍历用 `os.walk` 剪枝，下列目录整棵子树不进入：

`.git` · `.pytest_cache` · `.mypy_cache` · `__pycache__` · `.venv` · `venv` · `node_modules` · `dist` · `build` · `.ruff_cache`

未实现：文件大小上限、单行截断。两边仍整文件 `read_text()`。

---

## `read_file`

读单个文本文件，输出带真实行号。不要用它做全库搜索。

| 参数 | 作用 | 约束 |
|---|---|---|
| `path` | 要读的文件 | 必填，string。相对工作区或绝对路径；必须存在且为文件 |
| `offset` | 从哪一行开始读 | 可选，integer，默认 `1`，最小 `1`。超出总行数 → 报错 |
| `limit` | 这次最多返回多少行 | 可选，integer，默认 `200`，夹到 `[1, 500]` |

- `offset` + `limit` 用来分段读大文件，控制返回给模型的行数，不控制读入内存的大小。
- 空文件返回空文件提示。
- 行号格式 `{行号:>6}|{内容}`，与文件真实行号一致。

---

## `grep_search`

在工作区内搜文件内容，返回 `path:行号:该行文本`。用来定位，不要用它读完整文件。

| 参数 | 作用 | 约束 |
|---|---|---|
| `query` | 搜什么 | 必填，string，不能为空。默认当普通文本精确匹配（如 `def run(`），无需转义 |
| `path` | 从哪里开始搜 | 可选，string，默认整个工作区。可以是文件或目录；必须存在且在沙箱内 |
| `glob` | 只搜哪些文件名 | 可选，string，默认 `*`。按文件名 `fnmatch`，如 `*.py`、`*.json` |
| `case_insensitive` | 是否忽略大小写 | 可选，boolean，默认 `false` |
| `is_regex` | `query` 是否按正则解析 | 可选，boolean，默认 `false`。`true` 时才走正则（如 `TODO\|FIXME`），非法正则 → 报错 |
| `max_results` | 最多返回多少条命中 | 可选，integer，默认 `50`，夹到 `[1, 200]`。达到即截断并标明「已截断」 |

- `is_regex=false`（默认）时，括号、点号都是字面量，不会当正则语法。
- 二进制 / 非 UTF-8 静默跳过。
- 命中行原样返回，无单行长度上限。

---

## `edit_file`

对已存在的 UTF-8 文本文件做精确 Search/Replace，不创建新文件。不要返回整份文件内容。

| 参数 | 作用 | 约束 |
|---|---|---|
| `path` | 要改的文件 | 必填，string。必须存在且为文件，须在工作区内 |
| `old_string` | 被替换的原文本 | 必填，string，不能为空。须与文件内容精确匹配（含缩进与空格） |
| `new_string` | 替换后的文本 | 必填，string。允许 `""`（删除 `old_string`）。不得与 `old_string` 相同 |
| `replace_all` | 是否替换全部匹配 | 可选，boolean，默认 `false`。为 `false` 时 `old_string` 必须恰好出现 1 次 |

- `count == 0`：报错，建议先 `read_file` 确认内容和缩进。
- `count > 1` 且 `replace_all=false`：报错，要求扩大上下文或设 `replace_all=true`。
- 匹配前把文件和入参的 `\r\n` 归一成 `\n`，写回时还原原文件换行符，避免 Windows 文件匹配失败或被改成 `\n`。
- 先写同目录临时文件，再 `os.replace` 覆盖，避免写到一半损坏原文件。
- 返回 `已修改 {相对 POSIX 路径}（共替换 N 处）`。

---

## `write_file`

创建 UTF-8 文本文件，或在显式允许时整文件覆盖。修改已有文件请优先用 `edit_file`。不要回显 `content`。

| 参数 | 作用 | 约束 |
|---|---|---|
| `path` | 要写的文件 | 必填，string。须在工作区内；不能是已存在的目录（含工作区根） |
| `content` | 完整文件内容 | 必填，string。允许 `""`（如空 `__init__.py`） |
| `overwrite` | 已存在时是否覆盖 | 可选，boolean，默认 `false`。默认禁止覆盖，防止误改已有代码 |

- 路径校验必须在创建父目录之前；越出工作区 → `ValueError`，工作区外不得建目录或文件。
- 文件已存在且 `overwrite=false` → `FileExistsError`，提示改用 `edit_file` 或传 `overwrite=true`。
- 缺失的父目录会 `mkdir(parents=True)`。
- 与 `edit_file` 共用 `_atomic_write`：先写同目录临时文件再 `os.replace`；仅当目标文件已存在时才复制原权限。
- 返回 `已创建` 或 `已覆盖` + 相对 POSIX 路径 + 行数 + UTF-8 字节数。
