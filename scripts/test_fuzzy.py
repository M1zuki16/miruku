"""模糊查歌的准确度、稳定度与并发压测。

前置：真实模型与库；默认逐条用 B 站检索在线交叉验证，`--no-online` 关闭。
产物：`reports/fuzzy-test-YYYYMMDD-HHMM.md` 与 `.json`；`reports/` 不入库。
幂等：每次生成新报告，不改库。
失败：单条失败计入统计，不中断；在线核验不可用时报告里标出未核验条数。
用法：
    uv run python scripts/test_fuzzy.py                          # 30 条精选 + 在线核验
    uv run python scripts/test_fuzzy.py --cases 100 --seed 42    # 100 条随机抽样
    uv run python scripts/test_fuzzy.py --concurrency 20 --requests 300
    uv run python scripts/test_fuzzy.py --no-online              # 只跑本地

"""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
import statistics
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.adapters import bilibili  # noqa: E402
from miruku.app import build_context  # noqa: E402

# ---------------------------------------------------------------- 精选用例

CURATED: list[tuple[str, str, str, str]] = [
    ("系ぎて", "系ぎて", "exact", "日文精确"),
    ("系giて", "系ぎて", "typo", "中英混打错字"),
    ("tsunagite", "系ぎて", "romaji", "罗马音别名"),
    ("白茄子", "QZKago Requiem", "nickname", "社区外号"),
    ("茄皇", "QZKago Requiem", "nickname", "社区外号"),
    ("垃圾桶", "QZKago Requiem", "nickname", "外号片段"),
    ("白茄", "QZKago Requiem", "partial_alias", "别名截断"),
    ("QZKago", "QZKago Requiem", "partial_title", "标题片段"),
    ("中国人能飞", "World's end BLACKBOX", "nickname", "混音梗名"),
    ("世终黑盒", "World's end BLACKBOX", "nickname", "社区简称"),
    ("黑盒", "World's end BLACKBOX", "nickname", "短昵称"),
    ("超常maimai", "超常マイマイン", "nickname", "中文简称"),
    ("∀", "∀", "symbol", "单符号曲名"),
    ("B.B.K.K.B.K.K.", "B.B.K.K.B.K.K.", "symbol", "点号曲名"),
    ("bbkk", "B.B.K.K.B.K.K.", "alias", "缩写别名"),
    ("Åntinomiε", "Åntinomiε", "unicode", "官方异体字"),
    ("Åntinomiε", "Åntinomiε", "unicode", "用户常用异体"),
    ("千本桜", "千本桜", "exact", "日文精确"),
    ("千本樱", "千本桜", "variant", "简体字变体"),
    ("Xaleid", "Xaleid◆scopiX", "partial_title", "标题片段"),
    ("Xaleid◆scopiX", "Xaleid◆scopiX", "exact", "符号曲名"),
    ("PANDORA", "PANDORA PARADOXXX", "partial_title", "标题片段"),
    ("躯樹", "躯樹の墓守", "partial_title", "日文片段"),
    ("M@GICAL", "M@GICAL☆CURE! LOVE ♥ SHOT!", "partial_title", "符号片段"),
    ("SPILL OVER", "SPILL OVER COLORS", "partial_title", "标题片段"),
    ("baban", "BaBan!! －甘い罠－", "alias", "检索词别名"),
    ("系ぎて MASTER", "系ぎて", "noisy", "带难度后缀"),
    ("星空列车与白昼梦", "", "negative", "库内不存在"),
    ("asdfghjkl", "", "negative", "无意义串"),
    ("舞萌", "", "negative", "平台泛称"),
]

RUNS = 5


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    return "".join(ch for ch in s if ch.isalnum())


# ---------------------------------------------------------------- 随机抽样


def sample_cases(conn: sqlite3.Connection, n: int, seed: int = 42) -> list[tuple[str, str, str, str]]:
    """从曲库随机抽样：精确标题 / 别名 / 标题片段 / 错字。

    关键：抽样必须保证「答案唯一」，否则用例本身有歧义（多首都叫 Trust / 爱丽丝）。
    """
    from collections import Counter

    rnd = random.Random(seed)
    titles = [r[0] for r in conn.execute("SELECT title FROM songs WHERE length(title) >= 3")]
    norm_titles = Counter(norm(t) for t in titles)
    # 归一化后唯一（排除 Trust / TRUST 这种同名）
    titles = [t for t in titles if norm_titles[norm(t)] == 1]
    rnd.shuffle(titles)

    # 别名：按名字聚合，只保留唯一指向一首歌的
    alias_rows = conn.execute(
        "SELECT a.name AS name, MIN(s.title) AS title, COUNT(DISTINCT a.song_id) AS c "
        "FROM aliases a JOIN songs s ON s.id = a.song_id "
        "GROUP BY a.name HAVING c = 1"
    ).fetchall()
    aliases = [(r["name"], r["title"]) for r in alias_rows if r["name"] != r["title"] and len(r["name"]) >= 2]
    rnd.shuffle(aliases)

    def unique_fragment(frag: str) -> bool:
        f = norm(frag)
        return bool(f) and sum(1 for t in titles if f in norm(t)) == 1

    quotas = {
        "exact": int(n * 0.3),
        "alias": int(n * 0.4),
        "partial": int(n * 0.2),
    }
    quotas["typo"] = n - sum(quotas.values())
    cases: list[tuple[str, str, str, str]] = []
    used: set[str] = set()

    for t in titles:
        if len([c for c in cases if c[2] == "exact"]) >= quotas["exact"]:
            break
        if t in used:
            continue
        used.add(t)
        cases.append((t, t, "exact", "随机：精确标题"))

    for name, title in aliases:
        if len([c for c in cases if c[2] == "alias"]) >= quotas["alias"]:
            break
        if name in used or len(name) > 20:
            continue
        used.add(name)
        cases.append((name, title, "alias", "随机：别名"))

    for t in titles:
        if len([c for c in cases if c[2] == "partial"]) >= quotas["partial"]:
            break
        if len(t) < 6:
            continue
        frag = t[: max(3, len(t) // 2)]
        if frag in used or not unique_fragment(frag):
            continue
        used.add(frag)
        cases.append((frag, t, "partial", "随机：标题片段"))

    for t in titles:
        if len([c for c in cases if c[2] == "typo"]) >= quotas["typo"]:
            break
        if len(t) < 5:
            continue
        i = max(1, len(t) // 2)
        typo = t[:i] + t[i + 1:]
        if len(typo) < 3 or typo in used or norm(typo) in norm_titles:
            continue
        used.add(typo)
        cases.append((typo, t, "typo", "随机：删一个字"))

    return cases[:n]


# ---------------------------------------------------------------- 单条测试


@dataclass
class CaseResult:
    query: str
    expected: str
    category: str
    note: str
    top1: str = ""
    top3: list[str] = field(default_factory=list)
    score: float = 0.0
    latency_ms: list[int] = field(default_factory=list)
    stable: bool = True
    local_ok: bool = False
    online_ok: bool | None = None
    online_evidence: str = ""


def run_local(tools, query: str, expected: str) -> CaseResult:
    res = CaseResult(query, expected, "", "")
    outs = []
    for _ in range(RUNS):
        t0 = time.perf_counter()
        out = tools["search_songs"].handler(keyword=query, limit=3)
        res.latency_ms.append(int((time.perf_counter() - t0) * 1000))
        outs.append(tuple(c["title"] for c in out["candidates"]))
        res.top3 = [c["title"] for c in out["candidates"]]
        res.score = out["candidates"][0]["score"] if out["candidates"] else 0.0
        res.top1 = res.top3[0] if res.top3 else ""
    res.stable = len(set(outs)) == 1
    res.local_ok = (res.top1 == expected) if expected else (not res.top3)
    return res


def run_online(res: CaseResult) -> None:
    if not res.expected:
        res.online_ok = None
        res.online_evidence = "负例，无需在线确认"
        return
    target = norm(res.expected)
    for kw in (res.query, res.expected, "maimai " + res.expected):
        try:
            items = bilibili.search_videos(kw, limit=8, timeout=10)
        except Exception as exc:  # noqa: BLE001
            res.online_evidence = f"B站检索失败：{type(exc).__name__}"
            continue
        for it in items:
            if target and target in norm(it.title):
                res.online_ok = True
                res.online_evidence = f"B站「{kw}」命中：{it.title[:40]}"
                return
        if items:
            res.online_evidence = f"B站「{kw}」有结果但标题未含标准曲名（{items[0].title[:36]}）"
    res.online_ok = False


# ---------------------------------------------------------------- 并发压测


def _phase(tools, ctx, queries, baseline, workers, requests, cold: bool) -> dict:
    lats: list[float] = []
    errors: list[str] = []
    mismatches = 0

    def work(i: int):
        q = queries[i % len(queries)]
        if cold:
            ctx.tool_ctx.alias_index()._cache.clear()
        t0 = time.perf_counter()
        try:
            out = tools["search_songs"].handler(keyword=q, limit=3)
            el = (time.perf_counter() - t0) * 1000
            return q, tuple(c["title"] for c in out["candidates"]), el, None
        except Exception as exc:  # noqa: BLE001
            return q, None, (time.perf_counter() - t0) * 1000, repr(exc)

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for q, res, el, err in ex.map(work, range(requests)):
            lats.append(el)
            if err:
                errors.append(err)
                continue
            if res is not None and q in baseline and res != baseline[q]:
                mismatches += 1
    total = time.perf_counter() - started
    lats.sort()

    def pct(p: float) -> float:
        idx = min(len(lats) - 1, int(len(lats) * p))
        return round(lats[idx], 1)

    return {
        "workers": workers, "requests": requests, "cold": cold,
        "duration_s": round(total, 2),
        "throughput_rps": round(requests / total, 1) if total else 0,
        "errors": len(errors), "error_samples": errors[:3], "mismatches": mismatches,
        "p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99),
        "mean": round(statistics.mean(lats), 1) if lats else 0,
    }


def concurrency_test(tools, ctx, queries: list[str], workers: int, requests: int) -> dict:
    baseline: dict[str, tuple[str, ...]] = {}
    for q in {*queries}:
        out = tools["search_songs"].handler(keyword=q, limit=3)
        baseline[q] = tuple(c["title"] for c in out["candidates"])
    warm = _phase(tools, ctx, queries, baseline, workers, requests, cold=False)
    cold = _phase(tools, ctx, queries, baseline, workers, requests, cold=True)
    return {"warm": warm, "cold": cold}


# ---------------------------------------------------------------- 主流程


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=0, help="随机抽样条数；0 = 用 30 条精选")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-online", action="store_true")
    ap.add_argument("--online-limit", type=int, default=0, help="只对前 N 条做在线核验")
    ap.add_argument("--concurrency", type=int, default=0, help="并发线程数；0 = 跳过压测")
    ap.add_argument("--requests", type=int, default=300)
    args = ap.parse_args()

    ctx = build_context()
    tools = ctx.tools
    cases: list[tuple[str, str, str, str]]
    if args.cases:
        cases = sample_cases(ctx.conn, args.cases, args.seed)
        print(f"随机抽样 {len(cases)} 条（seed={args.seed}）")
    else:
        cases = list(CURATED)

    results: list[CaseResult] = []
    try:
        for idx, (q, expected, cat, note) in enumerate(cases):
            r = run_local(tools, q, expected)
            r.category, r.note = cat, note
            if not args.no_online and (not args.online_limit or idx < args.online_limit):
                run_online(r)
                time.sleep(0.3)
            results.append(r)
            if idx < 20 or not r.local_ok:
                flag = "OK " if r.local_ok else "FAIL"
                print(f"{flag} {q!r:24} -> {r.top1 or '(none)':28} expect={expected or '-'}")
        conc = concurrency_test(tools, ctx, [c[0] for c in cases if c[1]], args.concurrency, args.requests) if args.concurrency else None
    finally:
        ctx.close()

    total = [r for r in results if r.expected]
    neg = [r for r in results if not r.expected]
    acc = sum(1 for r in total if r.local_ok) / max(1, len(total))
    online_pool = [r for r in total if r.online_ok is not None]
    online_ok = sum(1 for r in online_pool if r.online_ok) / max(1, len(online_pool))
    stable = sum(1 for r in results if r.stable) / len(results)
    lats = sorted(ms for r in results for ms in r.latency_ms)
    p50 = lats[len(lats) // 2]
    p95 = lats[int(len(lats) * 0.95) - 1]
    neg_ok = sum(1 for r in neg if r.local_ok)

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    outdir = ROOT / "reports"
    outdir.mkdir(exist_ok=True)
    md = outdir / f"fuzzy-test-{stamp}.md"
    js = outdir / f"fuzzy-test-{stamp}.json"

    lines = [
        f"# 模糊查歌测试报告 {stamp}",
        "",
        f"用例来源：{'随机抽样 ' + str(args.cases) + ' 条（seed=' + str(args.seed) + '）' if args.cases else '30 条精选'}",
        "",
        "## 汇总",
        "",
        f"- 用例：正例 {len(total)} 条 + 负例 {len(neg)} 条",
        f"- **准确率（top1）**：{sum(1 for r in total if r.local_ok)}/{len(total)} = {acc:.1%}",
        f"- **在线确认率（B 站）**：{sum(1 for r in online_pool if r.online_ok)}/{len(online_pool)} = {online_ok:.1%}",
        f"- **稳定度（{RUNS} 次一致）**：{sum(1 for r in results if r.stable)}/{len(results)} = {stable:.1%}",
        f"- 负例正确：{neg_ok}/{len(neg)}",
        f"- 单次延迟：p50 {p50}ms / p95 {p95}ms",
    ]
    if conc:
        lines += ["", "## 并发压测", ""]
        for _name, ph in conc.items():
            tag = "冷启动（每次清缓存）" if ph["cold"] else "热缓存"
            lines.append(
                f"- **{tag}**：{ph['workers']} 线程 × {ph['requests']} 请求，"
                f"耗时 {ph['duration_s']}s，吞吐 {ph['throughput_rps']} rps；"
                f"p50 {ph['p50']}ms / p95 {ph['p95']}ms / p99 {ph['p99']}ms；"
                f"错误 {ph['errors']}，结果不一致 {ph['mismatches']}"
            )
            if ph["error_samples"]:
                lines.append(f"  - 错误样例：{ph['error_samples']}")

    lines += ["", "## 逐条", "", "| # | 查询 | 类别 | top1 | 期望 | 本地 | 在线 | 稳定 | 耗时 | 依据 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(results, 1):
        online_cell = "-" if r.online_ok is None else ("✅" if r.online_ok else "❌")
        lines.append(
            f"| {i} | `{r.query}` | {r.category} | {r.top1 or '—'} | {r.expected or '（负例）'} | "
            f"{'✅' if r.local_ok else '❌'} | {online_cell} | {'✅' if r.stable else '❌'} | "
            f"{r.latency_ms[0]}ms | {r.online_evidence[:50]} |"
        )
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js.write_text(json.dumps({"summary": {"accuracy": acc, "online": online_ok, "stable": stable,
                                          "neg_ok": neg_ok, "p50": p50, "p95": p95},
                              "concurrency": conc, "cases": [r.__dict__ for r in results]},
                             ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\naccuracy={acc:.1%} online={online_ok:.1%} stable={stable:.1%} neg={neg_ok}/{len(neg)} p50={p50}ms p95={p95}ms")
    if conc:
        for name, ph in conc.items():
            print(f"concurrency[{name}] {ph['workers']}x{ph['requests']} err={ph['errors']} mismatch={ph['mismatches']} "
                  f"p95={ph['p95']}ms p99={ph['p99']}ms rps={ph['throughput_rps']}")
    print("report:", md)
    return 0 if acc >= 0.85 and stable == 1.0 else 1


if __name__ == "__main__":
    sys.exit(main())
