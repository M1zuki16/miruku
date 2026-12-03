"""迁移后对表数量与关键行数做断言。

前置：库已迁移（`uv run python scripts/migrate.py --up`）。
产物：只打印逐项 PASS/FAIL，不写盘。
幂等：只读。
失败：`--stage schema` 允许百科表为空；`--stage full` 要求 `wiki_section=81` 且四要素缺失为 0。
       任一不符退出码 1。
用法：
    uv run python scripts/check_invariants.py
    uv run python scripts/check_invariants.py --db data/backups/copy.db --stage schema

"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "miruku.db"

#: 主库 7 表 -> 行数（实测基线）
MAIN7 = {
    "songs": 1817,
    "sheets": 7455,
    "aliases": 5415,
    "versions": 28,
    "tags": 21,
    "tag_sheets": 7239,
    "cn_songs": 1303,
}
#: 派生 5 表 -> 行数
DETAIL5 = {
    "sheet_note_counts": 7391,
    "sheet_tolerance": 44346,
    "sheet_level_history": 20865,
    "sheet_server_override": 2948,
    "sheet_server_availability": 24350,
}
#: 水鱼表 -> 行数
DF = {
    "df_music": 1421,
    "df_chart_stat": 7105,
    "df_diff_data": 31,
    "df_rating_ranking": 147775,
    "df_snapshot_meta": 3,
    "df_chart": 5639,
    "df_chart_link": 7455,
}

WIKI_TABLES = (
    "wiki_article",
    "wiki_section",
    "wiki_term",
    "wiki_mechanic",
    "wiki_server_diff",
    "wiki_version_note",
    "wiki_claim",
)


class Checker:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.failures = 0
        self.total = 0

    def one(self, label: str, sql: str, expected: object) -> None:
        self.total += 1
        try:
            got = self.conn.execute(sql).fetchone()[0]
        except sqlite3.Error as exc:
            self.failures += 1
            print(f"FAIL {label}: SQL 出错 {exc}")
            return
        ok = got == expected
        if not ok:
            self.failures += 1
        status = "PASS" if ok else "FAIL"
        tail = "" if ok else f" 期望 {expected!r}"
        print(f"{status} {label}: {got!r}{tail}")

    def true(self, label: str, condition: bool, detail: str = "") -> None:
        self.total += 1
        if not condition:
            self.failures += 1
        status = "PASS" if condition else "FAIL"
        tail = f": {detail}" if detail else ""
        print(f"{status} {label}{tail}")


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return bool(row)


def columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument(
        "--stage",
        choices=("schema", "full"),
        default="schema",
        help="schema=迁移后；full=百科已入库",
    )
    args = ap.parse_args(argv)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = Checker(conn)

    print(f"== db={args.db} stage={args.stage} ==")
    c.one("I1  user_version", "PRAGMA user_version", 12)
    expected_tables = 31
    c.one(
        "I2  表数量",
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'",
        expected_tables,
    )
    c.one("I3  integrity_check", "PRAGMA integrity_check", "ok")

    for table, expected in MAIN7.items():
        c.one(f"I4  主库 {table}", f"SELECT COUNT(*) FROM {table}", expected)
    for table, expected in DETAIL5.items():
        c.one(f"I5  派生 {table}", f"SELECT COUNT(*) FROM {table}", expected)
    for table, expected in DF.items():
        c.one(f"I6  水鱼 {table}", f"SELECT COUNT(*) FROM {table}", expected)

    c.one("I7  max jp_baseline_level", "SELECT MAX(jp_baseline_level) FROM sheets", 15.0)
    c.one("I8  note_count NULL", "SELECT COUNT(*) FROM sheets WHERE note_count IS NULL", 64)
    c.one("I9  note_count = 0", "SELECT COUNT(*) FROM sheets WHERE note_count = 0", 0)
    c.one("I10 is_special=1", "SELECT COUNT(*) FROM sheets WHERE is_special = 1", 107)
    c.one(
        "I11 宴谱与 level 的 ? 等价",
        "SELECT COUNT(*) FROM sheets WHERE (is_special=1) <> (level LIKE '%?%')",
        0,
    )
    c.one("I12 internal_id NULL", "SELECT COUNT(*) FROM sheets WHERE internal_id IS NULL", 177)
    # H15 / 迁移 011：'无 reading' 统一成 NULL，空串归零
    c.one("I12a songs.reading 空串", "SELECT COUNT(*) FROM songs WHERE reading = ''", 0)
    c.one("I12b songs.reading NULL", "SELECT COUNT(*) FROM songs WHERE reading IS NULL", 1266)
    # H7 / 迁移 012：tag_sheets 重复组必须为 0
    c.one(
        "I12c tag_sheets 重复组",
        "SELECT COUNT(*) FROM (SELECT 1 FROM tag_sheets GROUP BY song_id, sheet_id, tag_id HAVING COUNT(*) > 1)",
        0,
    )
    c.one(
        "I13 分服日期全部标为代理",
        "SELECT COUNT(*) FROM sheet_server_availability WHERE date_kind <> 'global_proxy'",
        0,
    )
    c.one(
        "I14 分服日期来源标记",
        "SELECT COUNT(*) FROM sheet_server_availability WHERE source = 'global-releaseDate'",
        24350,
    )
    c.one("I15 v_standard_sheets 行数", "SELECT COUNT(*) FROM v_standard_sheets", 7348)
    c.one(
        "I16 df_chart_link 直连数",
        "SELECT COUNT(*) FROM df_chart_link WHERE linked_by = 'internal_id'",
        5562,
    )
    c.one(
        "I17 df_chart_link 兜底数",
        "SELECT COUNT(*) FROM df_chart_link WHERE linked_by = 'none'",
        1893,
    )

    sheets_cols = columns(conn, "sheets")
    c.true("I18 sheets 已无 internal_level", "internal_level" not in sheets_cols)
    c.true("I19 sheets 有 jp_baseline_level", "jp_baseline_level" in sheets_cols)
    c.true("I20 songs 有 debut_version", "debut_version" in columns(conn, "songs"))
    c.true("I21 aliases 4 列", len(columns(conn, "aliases")) == 4)
    c.true("I22 cn_songs 3 列", len(columns(conn, "cn_songs")) == 3)
    c.true(
        "I23 sheet_server_availability 7 列",
        len(columns(conn, "sheet_server_availability")) == 7,
    )
    c.true(
        "I24 旧表名已消失",
        not table_exists(conn, "sheet_server_release"),
    )
    c.true(
        "I25 无临时残留表",
        not any(table_exists(conn, t) for t in ("_sheets_new", "_sheets_old", "_aliases_new", "_aliases_old", "_release_old")),
    )
    c.one(
        "I26 aliases source 待回填(NULL)",
        "SELECT COUNT(*) FROM aliases WHERE source IS NULL",
        5415 if args.stage == "schema" else 0,
    )

    for table in WIKI_TABLES:
        c.true(f"I27 百科表存在 {table}", table_exists(conn, table))
    missing = 0
    wiki_rows = 0
    for table in WIKI_TABLES:
        if table == "wiki_article":
            continue
        cols = columns(conn, table)
        need = [x for x in ("site", "source_url", "license", "fetched_at") if x in cols]
        for col in need:
            missing += int(
                conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE {col} IS NULL OR {col} = ''"
                ).fetchone()[0]
            )
        wiki_rows += int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    c.true("I28 百科四要素缺失行为 0", missing == 0, f"缺失 {missing} 行")
    if args.stage == "full":
        c.one("I29 wiki_article", "SELECT COUNT(*) FROM wiki_article", 3)
        c.one("I30 wiki_section", "SELECT COUNT(*) FROM wiki_section", 81)
        c.one(
            "I31 wiki_section stale 数(时效白名单)",
            "SELECT COUNT(*) FROM wiki_section WHERE stale = 1",
            3,
        )
    else:
        c.true("I29/I30 百科未灌数据（schema 阶段预期）", wiki_rows == 0, f"wiki 语义表行数合计 {wiki_rows}")

    conn.close()
    print(f"-- {c.total - c.failures}/{c.total} PASS, {c.failures} FAIL")
    print("PASS" if c.failures == 0 else "FAIL")
    return 0 if c.failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
