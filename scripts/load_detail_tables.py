"""建 5 张派生表并在单个事务里回填。

为什么单事务：事务内任一条断言失败立即 `ROLLBACK`，旧库保持可用。派生表算错不该拖垮主库。
前置：库已建成且含官网 v1 快照；默认先备份数据库，`--no-backup` 关闭。
产物：`sheet_note_counts`、`sheet_tolerance`、`sheet_level_history`、`sheet_server_override`、
      `sheet_server_availability`，定义见 `docs/data.md §3.2`。
幂等：只 `CREATE ... IF NOT EXISTS`，基础表走增量 upsert（不删行）；`--dry-run` 只比对不写库。
失败：断言失败即 `ROLLBACK`；`--check` 只跑断言，不改库。
用法：
    uv run python scripts/load_detail_tables.py --dry-run     # 只比对
    uv run python scripts/load_detail_tables.py               # 备份 → 建表 → 单事务写入 → 验证
    uv run python scripts/load_detail_tables.py --check       # 只跑断言

"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.domain.tolerance import FORMULA_VERSION, TARGET_RATES  # noqa: E402
from miruku.store import db, sync  # noqa: E402

DEFAULT_DB = ROOT / "data" / "miruku.db"
DEFAULT_SOURCE = ROOT / "data" / "raw" / "dxdata_v1_site.json"
DEFAULT_PATCHES = ROOT / "data" / "patches" / "cn_collection.yaml"
DEFAULT_ALIAS_SUPPLEMENT = ROOT / "kb" / "5-alias_supplement.txt"
DEFAULT_BACKUP_DIR = ROOT / "data" / "backups"
REPORT_DIR = ROOT / "reports" / "sampling"


def load_source(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1:
        raise SystemExit(f"schemaVersion 异常：{data.get('schemaVersion')}")
    songs = data["songs"]
    ids = [s["id"] for s in songs]
    if len(ids) != len(set(ids)):
        raise SystemExit("歌曲 ID 重复")
    sheet_ids = [sh["id"] for s in songs for sh in (s.get("sheets") or [])]
    if len(sheet_ids) != len(set(sheet_ids)):
        raise SystemExit("谱面 ID 重复")
    versions = {v["version"] for v in data["versions"]}
    bad = [sh["id"] for s in songs for sh in (s.get("sheets") or []) if sh.get("version") not in versions]
    bad += [s["id"] for s in songs if s.get("version") not in versions]
    if bad:
        raise SystemExit(f"版本不在 versions 中：{bad[:5]}")
    for sheet in (sh for s in songs for sh in (s.get("sheets") or [])):
        if set(sheet.get("serverIds") or []) - {"jp", "intl", "usa", "cn"}:
            raise SystemExit(f"非法 serverIds：{sheet['id']}")
    return data


def backup_db(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"miruku-{time.strftime('%Y%m%d-%H%M%S')}.db"
    src = sqlite3.connect(str(path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    check = sqlite3.connect(str(target))
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("备份 integrity_check 失败")
    finally:
        check.close()
    return target


def check_schema(conn: sqlite3.Connection) -> list[str]:
    problems = []
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in db.DETAIL_TABLES:
        if table not in tables:
            problems.append(f"缺表 {table}")
    indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    for idx in (
        "idx_note_counts_total", "idx_tolerance_target", "idx_level_history_version",
        "idx_server_override_server", "idx_server_release_server",
    ):
        if idx not in indexes:
            problems.append(f"缺索引 {idx}")
    return problems


def expected_counts(data: dict[str, Any]) -> dict[str, int]:
    sheets = [sh for s in data["songs"] for sh in (s.get("sheets") or [])]
    present = [sh for sh in sheets if (sh.get("noteCounts") or {}).get("total") is not None]
    return {
        "songs": len(data["songs"]),
        "sheets": len(sheets),
        "versions": len(data["versions"]),
        "tags": len(data.get("tags", [])),
        "tag_sheets": len(data.get("tagSongs", [])),
        "aliases_source": len(data.get("aliases", [])),
        "note_counts": len(present),
        "tolerance": len(present) * len(TARGET_RATES),
        "level_history": sum(len(sh.get("multiverInternalLevelValue") or {}) for sh in sheets),
        "server_override": sum(len(sh.get("serverOverrides") or {}) for sh in sheets),
        "server_release": 0,
        "note_missing": len(sheets) - len(present),
    }


def run_assertions(conn: sqlite3.Connection, data: dict[str, Any]) -> list[str]:
    """派生表与规模断言；返回失败清单（空 = 通过）。"""
    problems: list[str] = []
    want = expected_counts(data)
    counts = db.dataset_stats(conn)
    detail = db.detail_table_counts(conn)

    def q(sql: str, params: tuple[Any, ...] = ()) -> Any:
        return conn.execute(sql, params).fetchone()[0]

    # 分服日期期望行数取决于当前策略：
    # - 空表（默认）→ 0；
    # - 用户指示的「全局日期填充分服」→ 等于所有谱面 serverIds 的 (谱面,服) 对数。
    total_release = q("SELECT COUNT(*) FROM sheet_server_availability")
    global_release = q("SELECT COUNT(*) FROM sheet_server_availability WHERE source = 'global-releaseDate'")
    if total_release and global_release == total_release:
        expected_release = sum(
            len([s for s in (sheet.get("serverIds") or []) if s in ("jp", "intl", "usa", "cn")])
            for song in data["songs"]
            for sheet in (song.get("sheets") or [])
        )
    elif total_release:
        expected_release = total_release  # 混合/人工来源：不校验行数，只校验可追溯性
    else:
        expected_release = 0

    for key, expected in (
        ("songs", want["songs"]), ("sheets", want["sheets"]), ("versions", want["versions"]),
        ("tags", want["tags"]),
    ):
        if counts[key] != expected:
            problems.append(f"{key} 期望 {expected}，实际 {counts[key]}")
    for key, expected in (
        ("sheet_note_counts", want["note_counts"]),
        ("sheet_tolerance", want["tolerance"]),
        ("sheet_level_history", want["level_history"]),
        ("sheet_server_override", want["server_override"]),
        ("sheet_server_availability", expected_release),
    ):
        if detail[key] != expected:
            problems.append(f"{key} 期望 {expected}，实际 {detail[key]}")

    if q("SELECT COUNT(*) FROM sheets WHERE song_id NOT IN (SELECT id FROM songs)"):
        problems.append("存在孤儿谱面")
    if q("SELECT COUNT(*) FROM sheets WHERE version NOT IN (SELECT version FROM versions)"):
        problems.append("sheets.version 不在 versions 中")
    if q("SELECT COUNT(*) FROM songs WHERE version NOT IN (SELECT version FROM versions)"):
        problems.append("songs.version 不在 versions 中")
    if q("SELECT COUNT(*) FROM sheet_note_counts WHERE sheet_id NOT IN (SELECT id FROM sheets)"):
        problems.append("sheet_note_counts 有孤儿 sheet_id")
    if q("SELECT COUNT(*) FROM sheet_tolerance WHERE sheet_id NOT IN (SELECT id FROM sheets)"):
        problems.append("sheet_tolerance 有孤儿 sheet_id")
    if q("SELECT COUNT(*) FROM sheet_level_history WHERE sheet_id NOT IN (SELECT id FROM sheets)"):
        problems.append("sheet_level_history 有孤儿 sheet_id")
    if q("SELECT COUNT(*) FROM sheet_server_override WHERE sheet_id NOT IN (SELECT id FROM sheets)"):
        problems.append("sheet_server_override 有孤儿 sheet_id")

    server_order = ["jp", "intl", "usa", "cn"]
    for row in conn.execute("SELECT id, server_ids FROM sheets WHERE server_ids <> ''"):
        tokens = row[1].split(";")
        if any(t not in server_order for t in tokens):
            problems.append(f"server_ids 非法值：{row[0]}={row[1]}")
            break
        if tokens != [s for s in server_order if s in tokens]:
            problems.append(f"server_ids 顺序被破坏：{row[0]}={row[1]}")
            break

    if q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level IS NULL OR jp_baseline_level < 1.0 OR internal_level > 15.0"):
        problems.append("internal_level 越界（应 1.0–15.0）")
    if q("SELECT COUNT(*) FROM sheets WHERE note_count IS NOT NULL AND note_count < 0"):
        problems.append("note_count 为负")
    null_notes = q("SELECT COUNT(*) FROM sheets WHERE note_count IS NULL")
    if null_notes != want["note_missing"]:
        problems.append(f"note_count NULL 期望 {want['note_missing']}，实际 {null_notes}")
    if q("SELECT COUNT(*) FROM sheet_note_counts WHERE tap+hold+slide+touch+\"break\" <> total"):
        problems.append("sheet_note_counts 存在 sum != total")
    if q("SELECT COUNT(*) FROM sheet_tolerance WHERE formula_version IS NULL OR formula_version = ''"):
        problems.append("sheet_tolerance 有 formula_version 为空的行")
    if q("SELECT COUNT(*) FROM sheet_tolerance WHERE source NOT IN ('derived','page')"):
        problems.append("sheet_tolerance source 非法")
    if q("SELECT COUNT(*) FROM sheet_note_counts WHERE sheet_id IN"
         " (SELECT id FROM sheets WHERE note_count IS NULL)"):
        problems.append("缺物量的谱面却有物量分解行")
    if q("SELECT COUNT(*) FROM sheet_tolerance WHERE sheet_id IN"
         " (SELECT id FROM sheets WHERE note_count IS NULL)"):
        problems.append("缺物量的谱面却有分数线行")
    if q("SELECT COUNT(*) FROM sheet_level_history WHERE version NOT IN (SELECT version FROM versions)"):
        problems.append("定数历史里出现未知版本")
    if q("SELECT COUNT(*) FROM sheet_server_override WHERE server NOT IN ('jp','intl','usa','cn')"):
        problems.append("分服覆盖出现未知 server")
    # 分服日期：默认空表；若按用户指示用全局日期填充，则每行必须可追溯（source/source_url），
    # 且 server 必须是该谱面真实可游玩的服务器。
    total_release = q("SELECT COUNT(*) FROM sheet_server_availability")
    global_release = q("SELECT COUNT(*) FROM sheet_server_availability WHERE source = 'global-releaseDate'")
    if total_release == 0:
        expected_release = 0
    elif global_release == total_release:
        expected_release = sum(
            len([s for s in (sheet.get("serverIds") or []) if s in ("jp", "intl", "usa", "cn")])
            for song in data["songs"]
            for sheet in (song.get("sheets") or [])
        )
        if q("SELECT COUNT(*) FROM sheet_server_availability WHERE release_date IS NULL"):
            problems.append("global-releaseDate 行却有空的 release_date")
    else:
        # 混合来源（例如人工导入）：只要求可追溯，不校验行数
        expected_release = total_release
    if total_release:
        if q("SELECT COUNT(*) FROM sheet_server_availability WHERE source IS NULL OR source_url IS NULL"):
            problems.append("sheet_server_availability 有行但缺 source/source_url")
        bad_server_ref = q(
            "SELECT COUNT(*) FROM sheet_server_availability r JOIN sheets s ON s.id = r.sheet_id"
            " WHERE (';' || s.server_ids || ';') NOT LIKE ('%;' || r.server || ';%')"
        )
        if bad_server_ref:
            problems.append(f"分服日期的 server 不在该谱面 serverIds 里：{bad_server_ref} 行")
    # 别名：源别名必须全部在库（别名只增不删，所以只查包含关系）
    source_aliases = {(a.get("song_id"), a.get("name")) for a in data.get("aliases", [])}
    db_aliases = {(r[0], r[1]) for r in conn.execute("SELECT song_id, name FROM aliases")}
    if not source_aliases <= db_aliases:
        missing = source_aliases - db_aliases
        problems.append(f"源别名缺失 {len(missing)} 条（样例 {list(missing)[:3]}）")
    if q("SELECT COUNT(*) FROM tag_sheets") != want["tag_sheets"]:
        problems.append(f"tag_sheets 期望 {want['tag_sheets']}，实际 {q('SELECT COUNT(*) FROM tag_sheets')}")
    return problems


def diff_report(diff: sync.DatasetDiff) -> dict[str, Any]:
    return {
        "insert": diff.inserted,
        "update": diff.updated,
        "conflict": diff.conflicts,
        "tables": diff.summary(),
        "unknown_note_counts": diff.unknown_note_counts,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--patches", type=Path, default=DEFAULT_PATCHES)
    ap.add_argument("--alias-supplement", type=Path, default=DEFAULT_ALIAS_SUPPLEMENT)
    ap.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-backup", action="store_true")
    args = ap.parse_args()

    data = load_source(args.source)
    if not args.db.exists():
        print(f"目标库不存在：{args.db}")
        return 2

    conn = sqlite3.connect(str(args.db), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("写库前 integrity_check 失败，停止")
            return 2

        if args.check:
            problems = run_assertions(conn, data)
            print("\n".join(problems) if problems else "check: ok")
            return 0 if not problems else 1

        # 建表（幂等），只 CREATE ... IF NOT EXISTS
        db.init_schema(conn)
        problems = check_schema(conn)
        if problems:
            print("schema 检查失败：", problems)
            return 2
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("建表后 integrity_check 失败，停止")
            return 2
        print("schema: 5 张派生表 + 5 个索引就绪")

        # 差异比对
        diff = sync.diff_dataset(conn, data, formula_version=FORMULA_VERSION)
        report = diff_report(diff)
        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M")
        (REPORT_DIR / f"diff-{stamp}.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            "diff: insert={insert} update={update} conflict={conflict}".format(**report)
        )
        for name, table in diff.tables.items():
            print(
                f"  {name:26s} +{table.inserted:<6d} ~{table.updated:<6d} ={table.unchanged:<6d}"
                f" db_only={table.db_only:<6d} conflict={table.conflicts}"
            )
        if diff.conflicts:
            print("存在 CONFLICT，停止写库（见 diff 报告）")
            return 2
        if args.dry_run:
            print("dry-run：未写库")
            return 0

        backup_path = None
        if not args.no_backup:
            backup_path = backup_db(args.db, args.backup_dir)
            print(f"backup: {backup_path}")

        # 单事务写入
        changed = 0
        conn.execute("BEGIN IMMEDIATE")
        try:
            written = sync.apply_dataset(conn, diff)
            detail = db.load_sheet_details(conn, data, formula_version=FORMULA_VERSION)
            patched = db.apply_cn_patches(conn, db.load_patch_file(args.patches), commit=False)
            supplemented = db.load_alias_supplement(conn, args.alias_supplement, commit=False)
            problems = run_assertions(conn, data)
            if problems:
                raise RuntimeError("事务内断言失败：" + "；".join(problems[:6]))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            print("写入失败，已 ROLLBACK", file=sys.stderr)
            raise
        changed = sum(written.values())
        print(
            f"written: rows={changed} note_counts={detail.note_counts} tolerance={detail.tolerance}"
            f" level_history={detail.level_history} server_override={detail.server_override}"
            f" server_release={detail.server_release} unavailable={detail.unavailable}"
        )
        print(f"patches: changed={patched} alias_supplement=+{supplemented}")

        # 写后验证
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            print("写后 integrity_check 失败")
            return 2
        problems = run_assertions(conn, data)
        counts = db.dataset_stats(conn)
        detail_counts = db.detail_table_counts(conn)
        verify = {
            "generated_at": datetime.now(UTC).isoformat(),
            "db": str(args.db),
            "source": str(args.source),
            "formula_version": FORMULA_VERSION,
            "backup": str(backup_path) if backup_path else None,
            "integrity_check": "ok",
            "assertions": problems,
            "counts": counts,
            "detail_counts": detail_counts,
            "unknown_note_counts": diff.unknown_note_counts,
            "patches_changed": patched,
            "alias_supplement_added": supplemented,
        }
        (REPORT_DIR / f"verify-{stamp}.json").write_text(
            json.dumps(verify, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("verify:", problems if problems else "ok")
        print("detail counts:", detail_counts)
        return 0 if not problems else 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
