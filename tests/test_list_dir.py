from pathlib import Path
import os
import pytest
from clide.loop.tools.file_ops import ListDirTool


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "b.txt").write_bytes(b"hello")
    (tmp_path / "A.py").write_bytes(b"x" * 1536)  # 1.5KB

    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "nested.py").write_bytes(b"x = 1\n")
    (tmp_path / "sub" / "deep").mkdir()
    (tmp_path / "sub" / "deep" / "leaf.py").write_bytes(b"y = 2\n")

    (tmp_path / "Alpha").mkdir()
    (tmp_path / "empty_dir").mkdir()

    # 隐藏文件与隐藏目录
    (tmp_path / ".env").write_bytes(b"SECRET=1\n")
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "ci.yml").write_bytes(b"name: ci\n")

    # _SKIP_DIRS 中的高噪音目录
    for skip in (".git", "node_modules", "__pycache__"):
        d = tmp_path / skip
        d.mkdir()
        (d / "dummy.txt").write_bytes(b"ignored")

    return tmp_path


@pytest.fixture
def tool(workspace: Path) -> ListDirTool:
    return ListDirTool(workspace)


def test_default_root_tree_and_sorting(tool: ListDirTool):
    out = tool.run()
    lines = out.splitlines()

    assert lines[0] == "./（共 7 项）"
    # 目录在前且按字母忽略大小写排序，其次是文件
    assert lines[1:] == [
        "  Alpha/",
        "  empty_dir/",
        "  sub/",
        "    deep/",
        "    nested.py (6B)",
        "  A.py (1.5KB)",
        "  b.txt (5B)",
    ]


def test_skips_noise_and_hidden_by_default(tool: ListDirTool):
    out = tool.run()
    for name in (".git", "node_modules", "__pycache__", ".env", ".github"):
        assert name not in out


def test_include_hidden_shows_dotfiles_but_still_skips_noise(tool: ListDirTool):
    out = tool.run(include_hidden=True)
    assert "  .env (9B)" in out
    assert "  .github/" in out
    assert "    ci.yml (9B)" in out
    for skip in (".git/", "node_modules/", "__pycache__/"):
        assert skip not in out


def test_subdir_path_and_empty_path_string(tool: ListDirTool):
    sub_out = tool.run(path="sub")
    assert sub_out.splitlines() == [
        "sub/（共 3 项）",
        "  deep/",
        "    leaf.py (6B)",
        "  nested.py (6B)",
    ]

    empty_path_out = tool.run(path="")
    assert empty_path_out.startswith("./（共 7 项）")


def test_max_depth_controls_recursion(tool: ListDirTool, workspace: Path):
    depth1 = tool.run(max_depth=1)
    assert "  sub/" in depth1
    assert "nested.py" not in depth1
    assert "deep/" not in depth1

    depth3 = tool.run(max_depth=3)
    assert "      leaf.py (6B)" in depth3

    # 构造 6 层嵌套目录，验证 max_depth 上限被夹紧到 5
    cur = workspace / "d1"
    for name in ("d2", "d3", "d4", "d5", "d6"):
        cur = cur / name
    cur.mkdir(parents=True)
    (cur / "too_deep.txt").write_text("x", encoding="utf-8")

    clamped_max = tool.run(path="d1", max_depth=99)
    assert "d6/" in clamped_max
    assert "too_deep.txt" not in clamped_max

    clamped_min = tool.run(max_depth=0)
    assert "nested.py" not in clamped_min


def test_max_entries_truncates(tool: ListDirTool):
    out = tool.run(max_entries=3)
    lines = out.splitlines()
    assert "已截断" in lines[0]
    assert "最多 3 项" in lines[0]
    assert len(lines[1:]) == 3


def test_empty_directory(tool: ListDirTool, workspace: Path):
    assert tool.run(path="empty_dir") == "empty_dir/（空目录）"

    only_hidden = workspace / "only_hidden"
    only_hidden.mkdir()
    (only_hidden / ".secret").write_text("1", encoding="utf-8")
    assert tool.run(path="only_hidden") == "only_hidden/（空目录）"


def test_symlink_is_not_recursed(tool: ListDirTool, workspace: Path):
    loop_link = workspace / "sub" / "loop"
    try:
        os.symlink(workspace / "sub", loop_link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前环境无权限创建符号链接")

    out = tool.run(path="sub", max_depth=5)
    assert "loop -> " in out
    # 确认没有发生无限递归或超出正常条目数
    assert "已截断" not in out


def test_nonexistent_path_raises(tool: ListDirTool):
    with pytest.raises(FileNotFoundError, match="不存在"):
        tool.run(path="no_such_dir")


def test_file_path_raises(tool: ListDirTool):
    with pytest.raises(NotADirectoryError, match="不是目录"):
        tool.run(path="b.txt")


def test_cannot_escape_workspace(tool: ListDirTool):
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="..")
    with pytest.raises(ValueError, match="超出工作目录"):
        tool.run(path="../outside")


@pytest.mark.parametrize(
    ("num_bytes", "expected"),
    [
        (0, "0B"),
        (512, "512B"),
        (1023, "1023B"),
        (1024, "1.0KB"),
        (1536, "1.5KB"),
        (1024**2, "1.0MB"),
        (int(2.5 * 1024**2), "2.5MB"),
        (1024**3, "1.0GB"),
        (2 * 1024**3, "2.0GB"),
    ],
)
def test_format_size(num_bytes: int, expected: str):
    assert ListDirTool._format_size(num_bytes) == expected
