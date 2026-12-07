"""按 `migrations/*.sql` 的 `user_version` 顺序执行 up / down。

前置：`migrations/` 在；`--db` 可指向副本演练。
产物：改 schema 与 `PRAGMA user_version`。
幂等：已应用的版本跳过，连跑两次第二次是 no-op；`up → down → up` 结束后结构与行数完全还原
      （`tests/unit/test_migrations.py`）。
失败：每个文件自带 `BEGIN IMMEDIATE ... COMMIT`，运行器不额外开事务；单文件失败即停，版本号不前进。
用法：
    uv run python scripts/migrate.py --status
    uv run python scripts/migrate.py --up                 # 应用到最新
    uv run python scripts/migrate.py --up --to 3          # 只到 3
    uv run python scripts/migrate.py --down --to 0        # 全部回滚
    uv run python scripts/migrate.py --up --db data/backups/copy.db

"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "migrations"
DEFAULT_DB = ROOT / "data" / "miruku.db"

UP_MARK = "-- [UP]"
DOWN_MARK = "-- [DOWN]"
VERSION_RE = re.compile(r"^-- user_version:\s*(\d+)", re.M)


class Migration:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.number = int(path.name.split("-", 1)[0])
        text = path.read_text(encoding="utf-8")
        found = VERSION_RE.search(text)
        self.version = int(found.group(1)) if found else self.number
        up_idx = text.find(UP_MARK)
        down_idx = text.find(DOWN_MARK)
        if up_idx < 0:
            raise ValueError(f"{path.name}: 缺少 {UP_MARK} 标记")
        self.up = text[up_idx + len(UP_MARK): down_idx if down_idx >= 0 else len(text)]
        self.down = text[down_idx + len(DOWN_MARK):] if down_idx >= 0 else ""

    @property
    def label(self) -> str:
        return f"{self.number:03d} {self.path.stem.split('-', 1)[1]} (v{self.version})"


def discover() -> list[Migration]:
    return [Migration(p) for p in sorted(MIGRATIONS.glob("*.sql"))]


def _execute(conn: sqlite3.Connection, body: str, mig: Migration, direction: str) -> None:
    try:
        conn.executescript(body)
    except Exception as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise SystemExit(f"FAILED [{direction}] {mig.label}: {exc}") from exc


def version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def apply_up(conn: sqlite3.Connection, mig: Migration) -> None:
    _execute(conn, mig.up, mig, "up")
    got = version(conn)
    if got != mig.version:
        raise SystemExit(f"FAILED [up] {mig.label}: user_version={got}，期望 {mig.version}")


def apply_down(conn: sqlite3.Connection, mig: Migration) -> None:
    _execute(conn, mig.down, mig, "down")
    got = version(conn)
    if got != mig.version - 1:
        raise SystemExit(f"FAILED [down] {mig.label}: user_version={got}，期望 {mig.version - 1}")


def table_count(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchone()
    return int(row[0])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="miruku 迁移运行器")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="目标库（演练时指向副本）")
    ap.add_argument("--status", action="store_true", help="只显示状态")
    ap.add_argument("--up", action="store_true", help="应用到最新（或 --to）")
    ap.add_argument("--down", action="store_true", help="回滚（到 --to，默认 0）")
    ap.add_argument("--to", type=int, default=None, help="目标 user_version")
    args = ap.parse_args(argv)

    db = Path(args.db)
    if not db.exists():
        raise SystemExit(f"找不到数据库：{db}")
    conn = sqlite3.connect(str(db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=OFF")

    migs = discover()
    cur = version(conn)
    if args.status or not (args.up or args.down):
        print(f"db={db}")
        print(f"user_version={cur}  tables={table_count(conn)}")
        for m in migs:
            mark = "applied" if cur >= m.version else "pending"
            print(f"  [{mark:7}] {m.label}")
        return 0

    if args.up:
        target = args.to
        for m in migs:
            if m.version <= cur:
                continue
            if target is not None and m.version > target:
                break
            apply_up(conn, m)
            cur = version(conn)
            print(f"up   {m.label} -> user_version={cur}, tables={table_count(conn)}")
    else:
        target = 0 if args.to is None else args.to
        for m in reversed(migs):
            if m.version > cur:
                continue
            if m.version <= target:
                break
            apply_down(conn, m)
            cur = version(conn)
            print(f"down {m.label} -> user_version={cur}, tables={table_count(conn)}")

    conn.execute("PRAGMA optimize")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
