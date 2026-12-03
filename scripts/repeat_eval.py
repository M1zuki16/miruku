"""同一用例跑 N 次，量化通过一致性、文本漂移与工具路径漂移。

前置：真实模型与 `data/miruku.db`；在线调用会产生费用。
产物：`reports/repeat-YYYYMMDD-HHMM.md` 与 `.json`；`reports/` 不入库，见 `docs/conventions.md §3.4`。
幂等：每次生成新报告，不改库。
失败：单条用例失败只记进报告，不中断整轮。低相似度行单独列出，供人工比对（筛选逻辑见
`tests/unit/test_repeat_eval.py`）。
用法：
    uv run python scripts/repeat_eval.py --repeat 3
    uv run python scripts/repeat_eval.py --repeat 3 --only G01,G21,G65
    uv run python scripts/repeat_eval.py --repeat 2 --limit 10

"""

from __future__ import annotations

import argparse
import difflib
import json
import statistics
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.agent.loop import OpenAIBackend  # noqa: E402
from miruku.app import build_context  # noqa: E402
from miruku.eval.runner import load_cases, run_case  # noqa: E402


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def _sim(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def low_sim_rows(rows: list[dict], threshold: float = 0.9) -> list[dict]:
    """按展示阈值筛「文本漂移最大」的用例（阈值是展示口径，不是业务断言）。"""
    return sorted(
        [r for r in rows if not r.get("skipped") and r.get("sim_mean", 1.0) < threshold],
        key=lambda r: r["sim_mean"],
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", type=str, default="")
    # TODO(ask): 默认 0.9 只是报告展示阈值，没有外部依据；如需入规范请给出口径
    ap.add_argument("--sim-threshold", type=float, default=0.9, help="文本漂移展示阈值（默认 0.9，自定口径）")
    args = ap.parse_args()

    cases = load_cases()
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        cases = [c for c in cases if c.id in wanted]
    if args.limit:
        cases = cases[: args.limit]

    ctx = build_context()
    backend = OpenAIBackend(
        base_url=ctx.settings.llm_base_url, api_key=ctx.settings.llm_api_key,
        model=ctx.settings.llm_model, temperature=ctx.settings.llm_temperature,
        timeout=ctx.settings.llm_timeout,
    )
    rows: list[dict] = []
    started = time.time()
    try:
        for case in cases:
            runs = []
            for _ in range(args.repeat):
                r = run_case(ctx, case, backend, max_steps=ctx.settings.llm_max_steps)
                runs.append(r)
            passes = sum(1 for r in runs if r.passed and not r.skipped)
            sims = [round(_sim(a.reply, b.reply), 3) for i, a in enumerate(runs) for b in runs[i + 1:]]
            tools = Counter(tuple(r.tool_calls) for r in runs)
            rows.append({
                "id": case.id, "category": case.category, "kind": case.kind,
                "repeat": args.repeat, "passed": passes,
                "skipped": all(r.skipped for r in runs),
                "sim_mean": round(statistics.mean(sims), 3) if sims else 1.0,
                "sim_min": min(sims) if sims else 1.0,
                "tool_paths": len(tools),
                "tool_sequences": [list(r.tool_calls) for r in runs],
                "reasons": sorted({x for r in runs for x in r.reasons}),
                "latency": [r.latency_ms for r in runs],
            })
            print(f"{case.id}: pass {passes}/{args.repeat} sim={rows[-1]['sim_mean']:.3f} tools={rows[-1]['tool_paths']}")
    finally:
        ctx.close()

    auto = [r for r in rows if not r["skipped"]]
    stable_pass = sum(1 for r in auto if r["passed"] == r["repeat"])
    flaky = [r for r in auto if 0 < r["passed"] < r["repeat"]]
    failed = [r for r in auto if r["passed"] == 0]
    drift_tools = [r for r in auto if r["tool_paths"] > 1]
    low_sim = low_sim_rows(auto, args.sim_threshold)[:10]

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "reports"
    md = out / f"repeat-{stamp}.md"
    js = out / f"repeat-{stamp}.json"
    lines = [
        f"# 重复采样报告 {stamp}",
        "",
        f"- 用例 {len(cases)} 条 × {args.repeat} 次（自动 {len(auto)} 条）",
        f"- 全稳定通过：{stable_pass}/{len(auto)}",
        f"- 波动（通过 1..{args.repeat-1} 次）：{len(flaky)} 条",
        f"- 全失败：{len(failed)} 条",
        f"- 工具路径不唯一：{len(drift_tools)} 条",
        f"- 平均耗时：{time.time()-started:.0f}s",
        f"- 文本漂移展示阈值：{args.sim_threshold}（自定口径，无外部来源；TODO(ask)）",
        "",
        "## 波动用例",
        "",
        "| ID | 通过 | 文本相似度 | 工具路径数 | 失败原因 |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(flaky, key=lambda x: (x["passed"], x["sim_mean"])):
        lines.append(f"| {r['id']} | {r['passed']}/{args.repeat} | {r['sim_mean']:.3f} | {r['tool_paths']} | {'; '.join(r['reasons'])[:80]} |")
    if not flaky:
        lines.append("| — | 无 | — | — | — |")
    lines += ["", f"## 文本漂移最大（相似度 < {args.sim_threshold}）", "", "| ID | 相似度均值 | 最小 | 通过 |", "|---|---|---|---|"]
    for r in low_sim:
        lines.append(f"| {r['id']} | {r['sim_mean']:.3f} | {r['sim_min']:.3f} | {r['passed']}/{args.repeat} |")
    if not low_sim:
        lines.append("| — | 无 | — | — |")
    lines += ["", "## 全量", "", "| ID | 通过 | sim | 工具路径 | 耗时(ms) |", "|---|---|---|---|---|"]
    for r in rows:
        status = "跳过" if r["skipped"] else f"{r['passed']}/{r['repeat']}"
        lines.append(f"| {r['id']} | {status} | {r['sim_mean']:.3f} | {r['tool_paths']} | {r['latency']} |")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nstable={stable_pass}/{len(auto)} flaky={len(flaky)} failed={len(failed)} tool_drift={len(drift_tools)}")
    print("report:", md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
