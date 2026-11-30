"""用 SQLite backup API 冷备数据文件本身（含 WAL），另存表行数与 schema dump。

与 `scripts/backup_data.py` 的分工：后者打 `data/raw` 的原始 JSON；本脚本复制数据库文件，
用于迁移前冷备与回滚。
前置：`data/miruku.db` 存在（`--db` 可指定别的库）。
产物：`data/backups/` 下的副本、行数快照与 schema dump。
幂等：每次生成新副本，不改源库。
失败：源库不存在时直接退出；副本 integrity_check 不过退出码 1。
用法：
    uv run python scripts/db_backup.py
    uv run python scripts/db_backup.py --tag before-migration

"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "miruku.db"
BACKUPS = ROOT / "data" / "backups"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    names = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {name: int(conn.execute(f"SELECT COUNT(*) FROM \"{name}\"").fetchone()[0]) for name in names}


def schema_dump(conn: sqlite3.Connection) -> str:
    rows = conn.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type, name"
    ).fetchall()
    return "\n\n".join(f"-- {t} {n}\n{sql};" for t, n, sql in rows) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="数据库冷备份")
    ap.add_argument("--tag", default="pre-schema-v1", help="文件名标签")
    ap.add_argument("--db", default=str(DB))
    args = ap.parse_args(argv)

    src_path = Path(args.db)
    if not src_path.exists():
        raise SystemExit(f"找不到数据库：{src_path}")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = BACKUPS / f"miruku-{stamp}-{args.tag}.db"
    meta_path = BACKUPS / f"miruku-{stamp}-{args.tag}.json"
    sql_path = BACKUPS / f"miruku-{stamp}-{args.tag}.schema.sql"

    src = sqlite3.connect(str(src_path))
    dst = sqlite3.connect(str(out))
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
        integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        counts = table_counts(dst)
        schema = schema_dump(dst)
        version = dst.execute("PRAGMA user_version").fetchone()[0]
    finally:
        dst.close()
        src.close()

    sql_path.write_text(schema, encoding="utf-8")
    digest = sha256_file(out)
    meta = {
        "source": str(src_path.relative_to(ROOT)),
        "backup": str(out.relative_to(ROOT)),
        "schema_sql": str(sql_path.relative_to(ROOT)),
        "sha256": digest,
        "bytes": out.stat().st_size,
        "user_version": version,
        "integrity_check": integrity,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "table_counts": counts,
        "table_total": sum(counts.values()),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"backup    {out.relative_to(ROOT)}  ({out.stat().st_size} B)")
    print(f"sha256    {digest}")
    print(f"integrity {integrity}")
    print(f"version   user_version={version}  tables={len(counts)}  rows={sum(counts.values())}")
    print(f"meta      {meta_path.relative_to(ROOT)}")
    print(f"schema    {sql_path.relative_to(ROOT)}")
    return 0 if integrity == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
