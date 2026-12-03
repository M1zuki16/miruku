"""跑 golden 用例并出报告（Markdown + JSON 各一份）。

保证：逐条按 checks 判分，报告写清用例数、通过率、逐条差异与跳过原因；
文件名精确到秒，同一分钟内跑两次不会互相覆盖。
不负责：不判文风（`style` 类跳过，留人工评审）、不改用例、不替人把「差一点」算成通过。

`--replay` 用 oracle 原文回放，只验「用例 + 判分 + 报告」这条流水线自洽；
回放没有工具轨迹，所以只靠 `expected_tool` 断言的用例必须跳过，不能算 PASS。
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ..agent.loop import ChatBackend, run_turn
from ..app import AppContext
from ..config import Settings, get_settings
from .judge import Verdict, judge_text

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_DIR = ROOT / "tests" / "golden"


@dataclass(frozen=True)
class Case:
    """一条 golden 用例。`kind` 取自 checks，`oracle` 有原文时才能参与回放。"""

    id: str
    category: str
    turns: list[str]
    kind: str
    checks: dict[str, Any]
    oracle_available: bool
    known_gap: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class CaseResult:
    """一条用例的执行结果；`skipped=True` 的不计入通过率分母。"""

    id: str
    category: str
    kind: str
    passed: bool
    reasons: list[str]
    reply: str = ""
    latency_ms: int = 0
    tool_calls: list[str] = field(default_factory=list)
    skipped: bool = False

    def row(self) -> str:
        """报告表格里的一行；差异摘要截到 120 字，避免一行撑破整张表。"""
        status = "跳过" if self.skipped else ("✅" if self.passed else "❌")
        diff = "" if self.passed or self.skipped else "; ".join(self.reasons)[:120]
        return f"| {self.id} | {self.category} | {self.kind} | {status} | {diff} |"


def load_cases(golden_dir: Path = GOLDEN_DIR) -> list[Case]:
    """读目录下所有 `*.yaml` 用例；类别缺省用文件名，`kind` 缺省按 `fact`。"""
    cases: list[Case] = []
    for path in sorted(golden_dir.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        category = data.get("category", path.stem)
        for c in data.get("cases", []):
            checks = c.get("checks", {}) or {}
            cases.append(
                Case(
                    id=c["id"], category=category, turns=list(c.get("turns", [])),
                    kind=checks.get("kind", "fact"), checks=checks,
                    oracle_available=bool(c.get("oracle")), known_gap=checks.get("known_gap"),
                    raw=c,
                )
            )
    return cases


def run_case(ctx: AppContext, case: Case, backend: ChatBackend, max_steps: int = 6) -> CaseResult:
    """跑一条用例（多轮时把上一轮的消息带进下一轮），返回结果与判分原因。

    跳过规则全部集中在开头：`style` 类、回放下的 `known_gap` / 无 oracle / 只靠工具断言，
    以及没有 turns 的用例。跳过不计入通过率分母，但会在报告里逐条列出。
    """
    if case.kind == "style":
        return CaseResult(case.id, case.category, case.kind, True, ["人工评审类，自动跳过"], skipped=True)
    if backend.name == "replay" and case.known_gap:
        # known_gap 是「有意与旧版回答不同」，回放必然对不上，判断它没有意义
        return CaseResult(case.id, case.category, case.kind, True, ["known_gap：有意与旧版不同，回放不适用"], skipped=True)
    if backend.name == "replay" and not case.oracle_available:
        # 新用例可能还没写 oracle，回放无从比对
        return CaseResult(case.id, case.category, case.kind, True,
                          ["没有可回放的 oracle（新用例）"], skipped=True)
    if backend.name == "replay" and not _has_text_assertion(case.checks):
        # 只靠 expected_tool 断言的用例，回放没有工具轨迹，判 PASS 就是假通过
        return CaseResult(case.id, case.category, case.kind, True,
                          ["只有工具路径断言，回放没有轨迹"], skipped=True)
    if not case.turns:
        return CaseResult(case.id, case.category, case.kind, False, ["用例没有 turns"], skipped=True)

    messages: list[dict[str, Any]] = [{"role": "system", "content": ctx.system_prompt}]
    started = datetime.now()
    result = None
    for text in case.turns:
        messages.append({"role": "user", "content": text})
        result = run_turn(backend, ctx.tools, messages, max_steps=max_steps)
        messages = result.messages
    elapsed = int((datetime.now() - started).total_seconds() * 1000)
    assert result is not None
    # 回放后端没有真实工具轨迹（oracle 是旧版回答），工具断言必须让位
    tool_names = None if backend.name == "replay" else [r.name for r in result.tool_calls]
    verdict: Verdict = judge_text(result.final_text, case.checks, tool_calls=tool_names)
    return CaseResult(
        id=case.id, category=case.category, kind=case.kind, passed=verdict.passed,
        reasons=verdict.reasons, reply=result.final_text, latency_ms=elapsed,
        tool_calls=[r.name for r in result.tool_calls],
    )


def _has_text_assertion(checks: dict[str, Any]) -> bool:
    """用例里是否有不依赖工具轨迹的断言——回放模式唯一能验的东西。"""
    return bool(
        checks.get("must_contain")
        or checks.get("must_contain_any")
        or checks.get("expect_numbers")
        or checks.get("kind") in ("refusal", "behavior", "practice", "numeric", "fact")
    )


def run_all(
    ctx: AppContext,
    backend: ChatBackend,
    cases: Sequence[Case] | None = None,
    *,
    limit: int | None = None,
    only: Iterable[str] | None = None,
) -> list[CaseResult]:
    selected = list(cases or load_cases())
    if only:
        wanted = set(only)
        selected = [c for c in selected if c.id in wanted]
    if limit:
        selected = selected[:limit]
    return [run_case(ctx, c, backend, max_steps=ctx.settings.llm_max_steps) for c in selected]


def summarize(results: Sequence[CaseResult]) -> dict[str, Any]:
    """汇总：跳过的不算分母；数值类只统计 A / B / D 三个类别（那才是能逐格核对的部分）。"""
    auto = [r for r in results if not r.skipped]
    numeric = [r for r in auto if r.kind in ("numeric", "fact") and r.category in ("A-song-lookup", "B-level-reverse", "D-rating-formula")]
    passed = sum(1 for r in auto if r.passed)
    by_cat: dict[str, list[CaseResult]] = {}
    for r in auto:
        by_cat.setdefault(r.category, []).append(r)
    return {
        "total": len(results),
        "auto": len(auto),
        "skipped": len(results) - len(auto),
        "passed": passed,
        "pass_rate": (passed / len(auto)) if auto else 0.0,
        "numeric_total": len(numeric),
        "numeric_passed": sum(1 for r in numeric if r.passed),
        "numeric_pass_rate": (sum(1 for r in numeric if r.passed) / len(numeric)) if numeric else 0.0,
        "by_category": {
            k: (sum(1 for r in v if r.passed), len(v)) for k, v in by_cat.items()
        },
    }


class ReplayBackend:
    """把 golden 里的 oracle 原文当回答回放。不花一次模型调用，就能验整条流水线是否自洽。

    某条 oracle 被判 fail，说明 checks 与 oracle 不一致，需要人工看一眼；
    这条路径不证明模型表现，只证明评测工具本身没坏。
    """

    name = "replay"

    def __init__(self, cases: Iterable[Case]) -> None:
        self._first: dict[str, str] = {}
        self._last: dict[str, str] = {}
        for c in cases:
            if not (c.oracle_available and c.turns):
                continue
            answer = ((c.raw.get("oracle") or {}).get("answer") or "").strip()
            if not answer:
                continue
            self._last[c.turns[-1]] = answer
            self._first.setdefault(c.turns[0], answer)

    def complete(self, messages, tools):
        for msg in reversed(list(messages)):
            if msg.get("role") == "user":
                text = msg.get("content", "")
                return {"content": self._last.get(text) or self._first.get(text) or "（无对应 oracle）", "tool_calls": []}
        return {"content": "（无对应 oracle）", "tool_calls": []}


def _git_head() -> str:
    """当前提交短哈希；不在 git 仓库或没有 git 时返回 `unknown`，报告照样能写。"""
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def write_report(
    results: Sequence[CaseResult],
    settings: Settings | None = None,
    *,
    out_dir: Path | None = None,
    backend_name: str = "unknown",
) -> Path:
    """写一份 Markdown 报告 + 一份同名的 JSON 明细，返回 Markdown 路径。

    `out_dir` 缺省是仓库根的 `reports/`（已 gitignore）：同样的用例跑两遍会得到两份文件，
    提交进去只是噪音（`docs/conventions.md §3.4`）。
    """
    settings = settings or get_settings()
    stats = summarize(results)
    out_dir = out_dir or ROOT / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    # 精确到秒：同一分钟内跑两次 --run 不会互相覆盖报告
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"eval-{stamp}.md"

    lines: list[str] = []
    lines.append(f"# 评测报告 {stamp}\n")
    lines.append("## 元信息\n")
    lines.append(f"- commit: `{_git_head()}`")
    # 快照日期读配置，不硬编码：以前写死过，报告元信息就和实际数据对不上
    lines.append(f"- 数据快照: {settings.data_snapshot}")
    lines.append(f"- 模型: `{settings.llm_model}`（{backend_name}），temperature={settings.llm_temperature}")
    lines.append(f"- 用例: {stats['total']} 条（自动 {stats['auto']}，跳过 {stats['skipped']}）\n")

    lines.append("## 汇总\n")
    lines.append(f"- 通过率: **{stats['passed']}/{stats['auto']} = {stats['pass_rate']:.1%}**（不含跳过）")
    lines.append(f"- 数值类（A+B+D）: **{stats['numeric_passed']}/{stats['numeric_total']} = {stats['numeric_pass_rate']:.1%}**（目标 100%）")
    lines.append("")
    lines.append("| 类别 | 通过/总数 |")
    lines.append("|---|---|")
    for cat, (p, n) in sorted(stats["by_category"].items()):
        lines.append(f"| {cat} | {p}/{n} |")

    lines.append("\n## 逐条\n")
    lines.append("| ID | 类别 | kind | 结果 | 差异摘要 |")
    lines.append("|---|---|---|---|---|")
    for r in results:
        lines.append(r.row())

    incomplete = [r for r in results if not r.passed and r.reasons and any("不完整" in x for x in r.reasons)]
    if incomplete:
        lines.append("\n## 回答不完整的条目\n")
        for r in incomplete:
            lines.append(f"- {r.id}: {'; '.join(r.reasons)}")

    gaps = [r for r in results if r.skipped]
    if gaps:
        lines.append("\n## 跳过\n")
        for r in gaps:
            lines.append(f"- {r.id}: {'; '.join(r.reasons)}")

    lines.append("\n## 说明\n")
    lines.append("同一用例换模型或改 prompt 后结果可能不同：排查时先分清是模型能力问题，还是 prompt 漏了约束。\n")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload: dict[str, Any] = {
        "results": [r.__dict__ for r in results],
    }
    (out_dir / f"eval-{stamp}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
