"""把 `data/wiki/*.md` 结构化并入 `wiki_*` 表。

前置：百科快照在 `data/wiki/`，清单由 `SOURCES.json` 登记（校验见 `tests/unit/test_wiki_kb.py`）。
产物：`wiki_*` 七张表；`reports/maintenance/wiki-coverage-<日期>.md` 与 `wiki-conflicts-<日期>.md`。
幂等：重复入库行数不变（`app.ensure_wiki` 同样幂等）。
失败：缺百科快照时直接退出，不写半截。
用法：
    uv run python scripts/wiki_ingest.py                 # 入库 + 出两份报告
    uv run python scripts/wiki_ingest.py --no-report     # 只入库
    uv run python scripts/wiki_ingest.py --db data/backups/rehearsal.db

"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.wiki.ingest import (  # noqa: E402
    ARTICLE_FILES,
    NA_REASONS,
    ingest,
    parse_articles,
)

DEFAULT_DB = ROOT / "data" / "miruku.db"
WIKI_DIR = ROOT / "data" / "wiki"
REPORT_DIR = ROOT / "reports" / "maintenance"

KINDS = {"TERM", "MECH", "DIFF", "VER", "CLAIM", "SEC", "NA"}


def _classify(plan: str) -> str:
    kinds = {k for k in plan.split("+") if k in KINDS}
    if "NA" in kinds:
        return "不适用"
    if kinds == {"SEC"}:
        return "容器"
    return "语义"


def write_coverage(articles, rows_by_table, out: Path) -> tuple[int, int, int]:
    semantic = container = na = 0
    for sec in articles:
        kind = _classify(sec.plan)
        if kind == "语义":
            semantic += 1
        elif kind == "容器":
            container += 1
        else:
            na += 1
    total = len(articles)
    lines = [
        f"# 百科覆盖率报告 · {date.today().isoformat()}",
        "",
        "> 分母固定是 81 个小节，每个小节必须有归属或「不适用 + 理由」。",
        f"> 数据来源：`data/wiki/SOURCES.json` 登记的 3 个快照（本次解析出 {total} 个小节）。",
        "",
        "## 1. 汇总",
        "",
        "| 类别 | 数量 | 含义 |",
        "|---|---:|---|",
        f"| 语义归属 | {semantic} | 进 TERM / MECH / DIFF / VER / CLAIM |",
        f"| 容器节 | {container} | 只有子节、自身无正文，只进 wiki_section |",
        f"| 不适用 | {na} | 逐条给理由（见下表） |",
        f"| **合计** | **{total}** | 语义 {semantic} + 容器 {container} + 不适用 {na} = 覆盖率 100% |",
        "",
        "## 2. 入库行数",
        "",
        "| 表 | 行数 |",
        "|---|---:|",
    ]
    for table, n in rows_by_table.items():
        lines.append(f"| {table} | {n} |")
    lines += [
        "",
        "## 3. 逐节归属表",
        "",
        "| # | 文件 | 小节 | 归属 | 类别 | 不适用理由 / 备注 |",
        "|---|---|---|---|---|---|",
    ]
    for sec in articles:
        reason = NA_REASONS.get((sec.article_file, sec.seq), "")
        lines.append(
            f"| {sec.seq} | {sec.article_file} | {sec.path} | {sec.plan} | {_classify(sec.plan)} | {reason} |"
        )
    missing_reason = [
        f"{s.article_file}#{s.seq}"
        for s in articles
        if "NA" in s.plan.split("+") and not NA_REASONS.get((s.article_file, s.seq))
    ]
    lines += [
        "",
        "## 4. 断言",
        "",
        "- 小节总数 == 81：" + ("PASS" if total == 81 else f"FAIL（{total}）"),
        "- 每个不适用小节都有理由："
        + ("PASS" if not missing_reason else f"FAIL {missing_reason}"),
        "",
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return semantic, container, na


def write_conflicts(conn: sqlite3.Connection, out: Path) -> int:
    rows = conn.execute(
        "SELECT c.claim_type, c.subject, c.value_text, c.compared_table, c.compared_key,"
        "       c.compared_value, s.path, a.site, c.source_url"
        "  FROM wiki_claim c"
        "  JOIN wiki_section s ON s.section_id = c.section_id"
        "  JOIN wiki_article a ON a.article_id = s.article_id"
        " WHERE c.conflict_with = 'mismatch'"
        " ORDER BY c.claim_type, c.subject"
    ).fetchall()
    if not rows:
        return 0
    lines = [
        f"# 百科数值冲突清单 · {date.today().isoformat()}",
        "",
        "> 冲突只记录不修改 —— 两边都不动，交人工确认。",
        "> 数值以 `docs/data.md` 与工具计算为准。",
        "",
        "| # | 类型 | 断言对象 | 百科值 | 库内值 | 来源小节 | 出处 |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(rows, start=1):
        lines.append(
            f"| {i} | {r['claim_type']} | {r['subject']} | {r['compared_key'] or r['value_text'][:40]} |"
            f" {r['compared_value']} | {r['path']} | {r['site']} · {r['source_url']} |"
        )
    lines.append("")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return len(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="百科结构化入库")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--wiki-dir", default=str(WIKI_DIR))
    ap.add_argument("--report-dir", default=str(REPORT_DIR))
    ap.add_argument("--no-report", action="store_true")
    args = ap.parse_args(argv)

    wiki_dir = Path(args.wiki_dir)
    for name in ARTICLE_FILES:
        if not (wiki_dir / name).is_file():
            raise SystemExit(f"缺少百科快照：{wiki_dir / name}")

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        stats = ingest(conn, wiki_dir)
        articles = parse_articles(wiki_dir)
        print("ingest:", stats)
        print("sections:", len(articles))
        if not args.no_report:
            report_dir = Path(args.report_dir)
            cov = report_dir / f"wiki-coverage-{date.today().isoformat()}.md"
            semantic, container, na = write_coverage(articles, stats, cov)
            print(f"coverage: semantic={semantic} container={container} na={na} total={len(articles)}")
            print(f"written  {cov}")
            conf = report_dir / f"wiki-conflicts-{date.today().isoformat()}.md"
            n = write_conflicts(conn, conf)
            print(f"conflicts: {n}" + (f" -> {conf}" if n else "（没有 mismatch）"))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
