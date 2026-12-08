"""逐个情报源做真实可达性检查：官方层与第三方层各跑一次，最后打印 PASS / FAIL。

前置：依赖已装（`uv sync`）；第三方层需要能访问 B 站与 `info-maimai.sega.jp`。
产物：只打印表格与结论，不写盘、不写库。
幂等：只发读请求；B 站有风控时会连续失败，同一轮里不重试（重试会让「偶发 412」看起来像没事）。
失败：官方层任一源不可用、或启用的第三方层不可用，退出码 1。
用法：
    uv run python scripts/check_intel_sources.py                 # 全部源
    uv run python scripts/check_intel_sources.py --official-only # 只查官方层
    uv run python scripts/check_intel_sources.py --offline       # 用夹具，不联网
    uv run python scripts/check_intel_sources.py --keyword "新曲" --limit 3

"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.adapters import intel_sources as isrc  # noqa: E402
from miruku.kb.wiki import source_meta  # noqa: E402


#: 日期只接受 YYYY-MM-DD 或空串：乱填的日期会让「这周有什么」这类问题答错。
def _date_ok(value: str) -> bool:
    if not value:
        return True
    parts = value.split("-")
    return (
        len(parts) == 3
        and [len(p) for p in parts] == [4, 2, 2]
        and all(p.isdigit() for p in parts)
    )


def _shape_problems(hits: list[isrc.IntelHit]) -> list[str]:
    """字段形状检查：层级合法、链接是 https、日期合法。"""
    out: list[str] = []
    for h in hits:
        if h.tier not in (isrc.TIER_OFFICIAL, isrc.TIER_THIRD_PARTY):
            out.append(f"{h.title[:20]}: tier={h.tier!r}")
        if not h.url.startswith("https://"):
            out.append(f"{h.title[:20]}: url={h.url[:40]!r}")
        if not _date_ok(h.pubdate):
            out.append(f"{h.title[:20]}: date={h.pubdate!r}")
    return out


def _probe(name: str, tier: str, fn) -> dict:
    """跑一个源；异常收成「不可用」，不把 traceback 抛给调用方。"""
    try:
        hits = fn()
    except Exception as exc:  # noqa: BLE001 - 检查脚本要把任何失败都收成一行结论
        return {"name": name, "tier": tier, "ok": False, "count": 0,
                "detail": f"{type(exc).__name__}: {exc}"}
    problems = _shape_problems(hits)
    top = hits[0].title[:32] if hits else ""
    detail = "；".join(problems) if problems else (top or "无结果")
    return {"name": name, "tier": tier, "ok": bool(hits) and not problems,
            "count": len(hits), "detail": detail}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keyword", default="新曲", help="检索词（默认「新曲」）")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--official-only", action="store_true", help="只查官方层")
    ap.add_argument("--offline", action="store_true", help="用夹具，不联网")
    args = ap.parse_args()

    limit = max(1, min(args.limit, 10))
    mock = args.offline
    rows: list[dict] = []

    # ---- 官方层 ----
    rows.append(_probe("B站官号（国服/日服）", isrc.TIER_OFFICIAL,
                       lambda: [isrc.IntelHit(title=i.title, url=i.url, snippet=i.snippet,
                                              tier=isrc.TIER_OFFICIAL, source=i.account,
                                              site="bilibili.com", pubdate=i.pubdate,
                                              account=i.account, uid=i.uid)
                                for i in isrc.search_official(args.keyword, limit=limit, mock=mock)]))
    rows.append(_probe("maimai 官方情报站", isrc.TIER_OFFICIAL,
                       lambda: isrc.search_official_site(args.keyword, limit=limit, mock=mock)))

    # ---- 第三方层 ----
    if not args.official_only:
        rows.append(_probe("B站资讯 UP（非官号）", isrc.TIER_THIRD_PARTY,
                           lambda: isrc.search_community(args.keyword, limit=limit, mock=mock)))
        wiki_dir = ROOT / "data" / "wiki"
        wiki = isrc.wiki_background(source_meta(wiki_dir)) if wiki_dir.is_dir() else []
        rows.append({"name": "百科快照（背景）", "tier": isrc.TIER_THIRD_PARTY, "ok": bool(wiki),
                     "count": len(wiki),
                     "detail": "、".join(f"{w['file']}@{w['captured_at']}" for w in wiki) or "清单缺失"})

    width = max(len(r["name"]) for r in rows)
    print(f"情报源检查（keyword={args.keyword!r} limit={limit} offline={mock}）")
    print(f"  {'源':<{width}}  {'层':<12} {'结果':<6} {'条数':>4}  说明")
    for r in rows:
        flag = "OK" if r["ok"] else "FAIL"
        print(f"  {r['name']:<{width}}  {r['tier']:<12} {flag:<6} {r['count']:>4}  {r['detail'][:80]}")

    official_bad = [r["name"] for r in rows if r["tier"] == isrc.TIER_OFFICIAL and not r["ok"]]
    third_bad = [r["name"] for r in rows if r["tier"] == isrc.TIER_THIRD_PARTY and not r["ok"]]
    if official_bad:
        print(f"\nFAIL：官方层不可用 → {', '.join(official_bad)}（先修官方层，不要拿第三方顶替）")
        return 1
    if third_bad and not args.official_only:
        print(f"\nFAIL：第三方层不可用 → {', '.join(third_bad)}（官方层正常；第三方挂了要如实说）")
        return 1
    scope = "官方层" if args.official_only else "官方层与启用的第三方层"
    print(f"\nPASS：{scope}都有结果，字段形状合法")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
