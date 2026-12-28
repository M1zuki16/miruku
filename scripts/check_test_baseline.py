"""文档里的单测基线必须等于实际跑出来的结果。

为什么要有这个东西：`README.md §7` 写着「586 passed + 1 skipped」时，其中那 1 条 skip 是
因为用例把前置写在了临时库上（`df_player_snapshot` 恒为空），文档和测试两边都没人发现；
基线数字一旦只是「写在那里」，过时也不会有人知道。`docs/conventions.md §5.1` 要求数字能复现，
这个脚本就是那条要求的执行者。

判定两件事，任何一件不符即退出码 1：
1. `README.md §7` 的 `<N> passed` 与实际 `passed` 数一致；
2. `README.md §7` 的「0 skipped」与实际 `skipped` 数一致。

前置与产物：会跑一遍全量单测（约 45 秒），不写盘；`--quiet` 只给结论。
用法：
    uv run python scripts/check_test_baseline.py
    uv run python scripts/check_test_baseline.py --verbose
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"

#: 文档里的基线句：「单测基线 601 passed、0 skipped」
_BASELINE = re.compile(r"单测基线\s*(\d+)\s*passed[、,\s]*(\d+)\s*skipped")


def documented_baseline() -> tuple[int, int]:
    """从 README §7 读出 (passed, skipped)；读不到就报错，不猜。"""
    m = _BASELINE.search(README.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit(
            "README.md 里没有找到基线句（应形如「单测基线 601 passed、0 skipped」）。"
            "先在 README §7 写上基线，本脚本才有比对对象。"
        )
    return int(m.group(1)), int(m.group(2))


def run_suite() -> tuple[int, int, int, int]:
    """跑一遍全量单测，返回真实的 (passed, skipped, xfailed, xpassed)。

    xfail/xpass 也读出来：它们既不算 passed 也不算 skipped，只比这两个数的话，
    将来有人把某条用例标成 `xfail` 会让总数静默偏一位而没人发现。仓库目前一条都没有，
    出现就是「有意的已知失败」，必须同时在 README 里写清楚。
    """
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "--no-header", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    tail = (proc.stdout or "") + (proc.stderr or "")
    passed = re.search(r"(\d+) passed", tail)
    skipped = re.search(r"(\d+) skipped", tail)
    xfailed = re.search(r"(\d+) xfailed", tail)
    xpassed = re.search(r"(\d+) xpassed", tail)
    if passed is None:
        print("FAIL：没从 pytest 输出里读到结果行，下面是末尾 20 行：")
        print("\n".join(tail.splitlines()[-20:]))
        raise SystemExit(1)
    if proc.returncode != 0:
        print(f"FAIL：pytest 退出码 {proc.returncode}（先把失败的用例修掉，再谈基线）")
        print("\n".join(tail.splitlines()[-20:]))
        raise SystemExit(1)
    return (
        int(passed.group(1)),
        int(skipped.group(1)) if skipped else 0,
        int(xfailed.group(1)) if xfailed else 0,
        int(xpassed.group(1)) if xpassed else 0,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true", help="打印两侧数字")
    args = ap.parse_args()

    doc_passed, doc_skipped = documented_baseline()
    real_passed, real_skipped, real_xfailed, real_xpassed = run_suite()
    if args.verbose:
        print(f"文档：{doc_passed} passed、{doc_skipped} skipped")
        print(
            f"实测：{real_passed} passed、{real_skipped} skipped"
            f"、{real_xfailed} xfailed、{real_xpassed} xpassed"
        )

    problems: list[str] = []
    if real_passed != doc_passed:
        problems.append(f"passed 对不上：文档 {doc_passed}，实测 {real_passed}")
    if real_skipped != doc_skipped:
        problems.append(
            f"skipped 对不上：文档 {doc_skipped}，实测 {real_skipped}"
            f"（{real_skipped} 条被跳过；确认它是有意的环境依赖，还是像曾经那样永久 skip）"
        )
    if real_xfailed:
        problems.append(f"有 {real_xfailed} 条 xfail：已知失败的用例不算过了，先在 README §7 写清原因")
    if real_xpassed:
        problems.append(f"有 {real_xpassed} 条 xpass：标记成「预期失败」的其实过了，把标记去掉")

    if problems:
        print(f"FAIL：{len(problems)} 处不一致")
        for p in problems:
            print(f"  - {p}")
        print("  下一步：把 README.md §7 的基线改成实测值；若是新增了 skip，先查清楚它为什么跳。")
        return 1

    print(f"PASS：基线一致（{real_passed} passed、{real_skipped} skipped）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
