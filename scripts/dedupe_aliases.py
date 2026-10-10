"""按 `(song_id, name)` 去重别名表，并建唯一索引。

为什么：官网 `aliases[]` 自带重复对（2,095 行 / 2,019 对），早期 `load_dataset()` 原样入库，
库里留下 76 行完全重复。
前置：库已建成；脚本先自行备份数据库（WAL 安全）。
产物：删除重复行、建 `idx_aliases_unique`、前后计数写到 `reports/sampling/alias-dedupe-*.json`。
幂等：重复执行命中 0 行；`miruku/store/db.py` 的 SCHEMA 已内置同样的幂等步骤。
失败：去重后仍有重复时退出码 1；`--dry-run` 只报告不写。
用法：
    uv run python scripts/dedupe_aliases.py --dry-run
    uv run python scripts/dedupe_aliases.py

"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DEFAULT_DB = ROOT / "data" / "miruku.db"
REPORT_DIR = ROOT / "reports" / "sampling"


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    total = conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0]
    unique = conn.execute("SELECT COUNT(*) FROM (SELECT DISTINCT song_id, name FROM aliases)").fetchone()[0]
    return {"rows": total, "unique_pairs": unique, "duplicates": total - unique}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not args.db.exists():
        print(f"目标库不存在：{args.db}")
        return 2

    conn = sqlite3.connect(str(args.db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("写库前 integrity_check 失败，停止")
            return 2
        before = counts(conn)
        print(f"before: rows={before['rows']} unique={before['unique_pairs']} duplicates={before['duplicates']}")
        if args.dry_run:
            print("dry-run：未写库")
            return 0

        backup = None
        if before["duplicates"]:
            backup_dir = ROOT / "data" / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup = backup_dir / f"miruku-{time.strftime('%Y%m%d-%H%M%S')}-pre-alias-dedupe.db"
            src = sqlite3.connect(str(args.db))
            dst = sqlite3.connect(str(backup))
            src.backup(dst)
            dst.close()
            src.close()
            print(f"backup: {backup}")

        conn.execute("BEGIN IMMEDIATE")
        try:
            cur = conn.execute(
                "DELETE FROM aliases WHERE rowid NOT IN"
                " (SELECT MIN(rowid) FROM aliases GROUP BY song_id, name)"
            )
            deleted = cur.rowcount
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_aliases_unique ON aliases(song_id, name)"
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            print("去重失败，已 ROLLBACK", file=sys.stderr)
            raise

        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("去重后 integrity_check 失败")
            return 2
        after = counts(conn)
        indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "db": str(args.db),
            "backup": str(backup) if backup else None,
            "deleted_rows": deleted,
            "before": before,
            "after": after,
            "unique_index": "idx_aliases_unique" in indexes,
            "integrity_check": "ok",
        }
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = REPORT_DIR / f"alias-dedupe-{stamp}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"after: rows={after['rows']} unique={after['unique_pairs']} duplicates={after['duplicates']}")
        print(f"deleted={deleted} unique_index={report['unique_index']}")
        print(f"report: {path}")
        return 0 if after["duplicates"] == 0 else 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
