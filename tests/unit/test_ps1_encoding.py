"""脚本编码：`.ps1` 必须带 UTF-8 BOM，`.cmd` 必须在第一个中文行之前 `chcp 65001`。

为什么值得两条测试：两天内踩了两次。`scripts/tasks.ps1` 加了 `baseline` 目标就整个解析失败
（无 BOM，中文被按 GBK 读，字节吃进引号 → `TerminatorExpectedAtEndOfString`）；
`start.cmd` 加了中文注释后 cmd 逐行误读，把 `chcp` 当成了 `rem` 的一部分。
两者报错都长得像语法错，看不出是编码问题。规则在 `docs/conventions.md §4.6`。

不测什么：不测脚本运行行为（那靠 `start.ps1` 手测与 CI），只测字节事实与顺序约束。
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

#: 仓库里所有面向用户的 PowerShell 脚本（含 scripts/ 下的）。
PS1_FILES = sorted(
    list(ROOT.glob("*.ps1")) + list((ROOT / "scripts").glob("*.ps1")),
    key=lambda p: p.name,
)

#: 面向用户的批处理入口。
CMD_FILES = sorted(ROOT.glob("*.cmd"), key=lambda p: p.name)


def test_script_files_exist() -> None:
    """至少要守到这几个文件，否则这些测试没在守任何东西。"""
    assert {"start.ps1", "tasks.ps1"} <= {p.name for p in PS1_FILES}
    assert "start.cmd" in {p.name for p in CMD_FILES}


@pytest.mark.parametrize("path", PS1_FILES, ids=lambda p: p.name)
def test_ps1_starts_with_utf8_bom(path: Path) -> None:
    """首三字节必须是 EF BB BF，否则中文 Windows 上 PowerShell 5.1 会解析失败。"""
    head = path.read_bytes()[:3]
    assert head == b"\xef\xbb\xbf", f"{path.name} 缺 UTF-8 BOM（见 docs/conventions.md §4.6）"


@pytest.mark.parametrize("path", CMD_FILES, ids=lambda p: p.name)
def test_cmd_has_no_bom_and_uses_crlf(path: Path) -> None:
    """cmd 不能带 BOM，且必须 CRLF——只有 LF 的批处理会被 cmd 逐行读错。"""
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"{path.name} 带 BOM：cmd 会把 BOM 当命令的一部分"
    assert b"\r\n" in raw, f"{path.name} 是 LF 行尾：cmd 解析批处理需要 CRLF"
    assert b"\n" not in raw.replace(b"\r\n", b""), f"{path.name} 混用了 LF 与 CRLF"


@pytest.mark.parametrize("path", CMD_FILES, ids=lambda p: p.name)
def test_cmd_switches_to_utf8_before_any_chinese(path: Path) -> None:
    """`chcp 65001` 必须在第一个非 ASCII 字节之前：否则 cmd 已按 GBK 读完那几行。"""
    lines = path.read_text(encoding="utf-8").splitlines()
    switch = next(
        (i for i, line in enumerate(lines) if line.strip().lower().startswith("chcp 65001")),
        None,
    )
    assert switch is not None, f"{path.name} 没有 chcp 65001"
    for index, line in enumerate(lines[:switch], start=1):
        assert line.isascii(), f"{path.name}:{index} 在 chcp 之前出现非 ASCII 字符：{line!r}"
