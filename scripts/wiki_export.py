"""查看或导出百科数据。

`wiki_*` 是主库常驻表，建库流程 `app.ensure_wiki` 会灌入；这里不提供剥离功能。
前置：库已建成。
产物：`--status` 打印计数；`--export <路径>` 写 JSON。
幂等：只读。
失败：库或表不存在时退出码非 0。
用法：
    uv run python scripts/wiki_export.py --status
    uv run python scripts/wiki_export.py --export data/wiki/export.json

"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "miruku.db"

def wiki_tables(conn: sqlite3.Connection) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'wiki_%' ORDER BY name"
        )
    ]


def status(conn: sqlite3.Connection) -> int:
    tables = wiki_tables(conn)
    print(f"wiki_* 表数量 = {len(tables)}")
    for t in tables:
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:<22} {n:>6}")
    return 0


def export(conn: sqlite3.Connection, out: Path) -> int:
    payload = {}
    for t in wiki_tables(conn):
        payload[t] = [dict(r) for r in conn.execute(f"SELECT * FROM {t}").fetchall()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"written {out}  ({sum(len(v) for v in payload.values())} 行)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="百科导出 / 剥离")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--export", type=Path, default=None)
    args = ap.parse_args(argv)
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        if args.export:
            return export(conn, args.export)
        return status(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
