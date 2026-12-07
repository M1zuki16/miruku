"""把全局 releaseDate 按 `serverIds` 复制到分服上线日期表。

为什么：dxdata 只有每张谱面一个全局日期，站点详情页切服也不改，严格口径下
`sheet_server_availability` 应为空；这里按「以网页更新内容为准」的取舍填充派生值。
前置：库已建成（`uv run miruku data`）。
产物：`sheet_server_availability` 每行带 `source='global-releaseDate'`、`source_url`、`fetched_at`。
幂等：重复执行写出行数相同；下架谱面（serverIds 为空）不写。
失败：`--dry-run` 只报告不写；完整性检查不过时退出码 1，库不会被改成半截。
用法：
    uv run python scripts/backfill_server_release.py --dry-run
    uv run python scripts/backfill_server_release.py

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

from miruku.store import db  # noqa: E402

DEFAULT_DB = ROOT / "data" / "miruku.db"
DEFAULT_SOURCE = ROOT / "data" / "raw" / "dxdata_v1_site.json"
API_URL = "https://miruku.dxrating.net/api/v1/dxdata"
REPORT_DIR = ROOT / "reports" / "sampling"


def expected_pairs(data: dict) -> int:
    return sum(
        len([s for s in (sheet.get("serverIds") or []) if s in {"jp", "intl", "usa", "cn"}])
        for song in data["songs"]
        for sheet in (song.get("sheets") or [])
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--source-url", default=API_URL)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    data = json.loads(args.source.read_text(encoding="utf-8"))
    expected = expected_pairs(data)
    print(f"expected (sheet, server) pairs: {expected}")

    conn = sqlite3.connect(str(args.db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("写库前 integrity_check 失败，停止")
            return 2
        if args.dry_run:
            print("dry-run：未写库")
            return 0

        backup_dir = ROOT / "data" / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"miruku-{time.strftime('%Y%m%d-%H%M%S')}-pre-server-release.db"
        src = sqlite3.connect(str(args.db))
        dst = sqlite3.connect(str(backup))
        src.backup(dst)
        dst.close()
        src.close()
        print(f"backup: {backup}")

        fetched = datetime.now(UTC).isoformat()
        conn.execute("BEGIN IMMEDIATE")
        try:
            written = db.backfill_server_release(
                conn, data, source_url=args.source_url, fetched_at=fetched
            )
            problems = []
            if conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0] != expected:
                problems.append("行数与预期不一致")
            if conn.execute(
                "SELECT COUNT(*) FROM sheet_server_availability WHERE source IS NULL OR source_url IS NULL"
            ).fetchone()[0]:
                problems.append("存在缺 source/source_url 的行")
            # 只允许写 serverIds 里真实存在的服务器
            bad = conn.execute(
                "SELECT COUNT(*) FROM sheet_server_availability r JOIN sheets s ON s.id = r.sheet_id"
                " WHERE (';' || s.server_ids || ';') NOT LIKE ('%;' || r.server || ';%')"
            ).fetchone()[0]
            if bad:
                problems.append(f"{bad} 行的 server 不在该谱面的 serverIds 里")
            if problems:
                raise RuntimeError("；".join(problems))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            print("写入失败，已 ROLLBACK", file=sys.stderr)
            raise

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0]
        by_server = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT server, COUNT(*) FROM sheet_server_availability GROUP BY server ORDER BY server"
            )
        }
        report = {
            "generated_at": datetime.now(UTC).isoformat(),
            "db": str(args.db),
            "source": str(args.source),
            "policy": "user-directed: copy global releaseDate to every playable server",
            "source_tag": db.SERVER_RELEASE_GLOBAL_SOURCE,
            "source_url": args.source_url,
            "inserted_or_updated": written,
            "rows": total,
            "expected": expected,
            "by_server": by_server,
            "backup": str(backup),
            "integrity_check": integrity,
            "caveat": "release_date 是全局/日服日期，不是各服真实上线日；查询时必须说明",
        }
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        path = REPORT_DIR / f"server-release-{time.strftime('%Y%m%d-%H%M%S')}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"written: {written} rows={total} by_server={by_server} integrity={integrity}")
        print(f"report: {path}")
        return 0 if integrity == "ok" and total == expected else 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
