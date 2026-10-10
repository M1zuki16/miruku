"""把别名出处（source / added_at）从 `data/aliases/aliases.csv` 补进库。

前置：迁移 002 已建列；语料 CSV 在仓库内，不联网。
产物：`aliases.source` 与 `added_at`；语料里尚未入库的别名会被补入，已有语义字段不动。
幂等：只填 source 仍为 NULL 的行，重跑不产生额外变化。
失败：回填后仍有 source 为空时退出码 1，留在 CI 里当检查用。
用法：
    uv run python scripts/backfill_alias_source.py

"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.config import get_settings  # noqa: E402
from miruku.store import db  # noqa: E402


def main(argv=None) -> int:
    settings = get_settings()
    conn = db.connect(settings.db_path)
    try:
        before = conn.execute("SELECT COUNT(*) FROM aliases WHERE source IS NULL").fetchone()[0]
        added = db.load_alias_corpus(conn, settings.alias_corpus_path)
        after = conn.execute("SELECT COUNT(*) FROM aliases WHERE source IS NULL").fetchone()[0]
        print(f"aliases: 新增 {added} 条；source 为空 {before} -> {after}")
        for row in conn.execute("SELECT source, COUNT(*) FROM aliases GROUP BY source ORDER BY 2 DESC"):
            print(f"  {row[0] or '(NULL)':<32} {row[1]:>6}")
    finally:
        conn.close()
    return 0 if after == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
