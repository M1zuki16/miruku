"""dxdata → SQLite 的增量同步（差异比对 + 单事务写入）。

保证：只做 `INSERT ... ON CONFLICT DO UPDATE` 与补缺行，**不 DELETE**。所以线上库可以
跟着新快照补数据，而不会删掉别名、人工补丁这类只存在库里的行。
比对与写入分两步（`diff_dataset` → `apply_dataset`），写入不 commit、交给调用方的事务，
中途失败不会留下写了一半的库。

不负责：不抓数据、不建库（全量装载在 `loader.py`）；父表之间的关联校验只报告不修复。
水鱼 `df_*` 表的同步走 `scripts/df_sync.py` —— 表域不同，`df_sync ranking` 会整表替换，
语义和这里相反。运行期不调用，只由维护脚本 `scripts/load_detail_tables.py` 使用。

比对分类：
- `INSERT`：源有、库无；
- `UPDATE`：同 ID 但字段有差异（记录字段名与前后值样例）；
- `UNCHANGED`：逐字段一致；
- `DB_ONLY`：库有、源无（不删除；别名和人工补丁都落在这里）；
- `CONFLICT`：重复 ID、孤儿谱面、非法 type/difficulty、版本不在 `versions` 中。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from miruku.store.db import (
    DETAIL_TABLES,
    FORMULA_VERSION,
    SERVER_RELEASE_GLOBAL_SOURCE,
    _loc,
    collect_detail_rows,
    collect_server_release_rows,
)

from .sync_rows import (
    _DETAIL_COMPARE,
    _INSERTS,
    _UPSERTS,
    _sheet_rows,
    _songs,
    _text,
)

# 与 `schema.SCHEMA` 的 CHECK 约束对应。宴谱（utage / utage2p）的 difficulty 是
# `【協】` 这类标签而不是 5 档，所以 difficulty 只在 dx / std 上校验。
VALID_TYPES = frozenset({"dx", "std", "utage", "utage2p"})
VALID_DIFFICULTIES = frozenset({"basic", "advanced", "expert", "master", "remaster"})
VALID_SERVERS = frozenset({"jp", "intl", "usa", "cn"})


@dataclass
class TableDiff:
    """一张表的比对结果。

    `upserts` / `inserts` 是真正要写的行；`samples` / `db_only_samples` /
    `conflict_samples` 只是给人看的样例，`max_samples` 只截样例、不影响任何计数。
    """

    name: str
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    db_only: int = 0
    conflicts: int = 0
    samples: list[dict[str, Any]] = field(default_factory=list)
    db_only_samples: list[str] = field(default_factory=list)
    conflict_samples: list[str] = field(default_factory=list)
    upserts: list[tuple[Any, ...]] = field(default_factory=list)
    inserts: list[tuple[Any, ...]] = field(default_factory=list)
    max_samples: int = 20

    @property
    def changed(self) -> int:
        return self.inserted + self.updated

    def as_dict(self) -> dict[str, Any]:
        return {
            "insert": self.inserted,
            "update": self.updated,
            "unchanged": self.unchanged,
            "db_only": self.db_only,
            "conflict": self.conflicts,
            "samples": self.samples,
            "db_only_samples": self.db_only_samples,
            "conflict_samples": self.conflict_samples,
        }


@dataclass
class DatasetDiff:
    """全库比对结果：`tables` 里每张表一份 `TableDiff`。

    `unknown_note_counts` 是缺 `noteCounts.total` 的谱面 id 列表 —— 不写进任何表，
    但要报出来：缺物量的谱面不会有容差行，静默跳过就变成了「看起来全部都有」。
    """

    tables: dict[str, TableDiff] = field(default_factory=dict)
    unknown_note_counts: list[str] = field(default_factory=list)

    @property
    def conflicts(self) -> int:
        return sum(t.conflicts for t in self.tables.values())

    @property
    def inserted(self) -> int:
        return sum(t.inserted for t in self.tables.values())

    @property
    def updated(self) -> int:
        return sum(t.updated for t in self.tables.values())

    def summary(self) -> dict[str, Any]:
        return {name: t.as_dict() for name, t in self.tables.items()}


# ---------------------------------------------------------------- diff helpers


def _diff_keyed(
    conn: sqlite3.Connection,
    name: str,
    sql: str,
    source_rows: list[tuple[Any, ...]],
    key_index: int | tuple[int, ...] = 0,
    *,
    skip: bool = False,
) -> TableDiff:
    """按主键逐行比对，产出 5 类计数与待写入行。

    主键为空、或源里同一主键出现两次，都记 `CONFLICT` 并跳过这一行：写进去要么撞主键，
    要么悄悄覆盖掉另一行 —— 两种都是数据事故，不是「差不多能过」。
    字段差异用 `zip(..., strict=False)` 比：历史库列比源少时仍要能比对，不该在这里抛错。
    """
    diff = TableDiff(name=name)
    if skip:
        return diff
    key_idx = (key_index,) if isinstance(key_index, int) else tuple(key_index)

    def _key(row: tuple[Any, ...]) -> Any:
        return row[key_idx[0]] if len(key_idx) == 1 else tuple(row[i] for i in key_idx)

    db_rows = {_key(tuple(row)): tuple(row) for row in conn.execute(sql)}
    seen: set[Any] = set()
    for row in source_rows:
        key = _key(row)
        if any(row[i] is None for i in key_idx):
            diff.conflicts += 1
            if len(diff.conflict_samples) < diff.max_samples:
                diff.conflict_samples.append(f"{name}: 主键为空 {row!r}")
            continue
        if key in seen:
            diff.conflicts += 1
            if len(diff.conflict_samples) < diff.max_samples:
                diff.conflict_samples.append(f"{name}: 源重复主键 {key}")
            continue
        seen.add(key)
        current = db_rows.get(key)
        if current is None:
            diff.inserted += 1
            diff.upserts.append(row)
        elif current == row:
            diff.unchanged += 1
        else:
            diff.updated += 1
            diff.upserts.append(row)
            if len(diff.samples) < diff.max_samples:
                fields = []
                for old, new in zip(current, row, strict=False):
                    if old != new:
                        fields.append({"old": old, "new": new})
                diff.samples.append({"key": key, "fields": fields[:8]})
    for key in db_rows:
        if key not in seen:
            diff.db_only += 1
            if len(diff.db_only_samples) < diff.max_samples:
                diff.db_only_samples.append(str(key))
    return diff


def _diff_multiset(
    conn: sqlite3.Connection,
    name: str,
    sql: str,
    source_rows: list[tuple[Any, ...]],
) -> TableDiff:
    """无主键表（aliases / tag_sheets）：只补缺行，库有的不算 UPDATE。

    比的是**集合**，所以源里同一行写两遍不算差异，库里多出来的行也不会被删。
    """
    diff = TableDiff(name=name)
    db_rows = {tuple(row) for row in conn.execute(sql)}
    have: dict[tuple[Any, ...], int] = {}
    for row in source_rows:
        if row in have:
            continue
        have[row] = 1
    for row in have:
        if row in db_rows:
            diff.unchanged += 1
        else:
            diff.inserted += 1
            diff.inserts.append(row)
    diff.db_only = len(db_rows - set(have))
    diff.db_only_samples = [str(r) for r in list(db_rows - set(have))[: diff.max_samples]]
    return diff


# 派生表比对列 `_DETAIL_COMPARE` 与写库 SQL `_UPSERTS`/`_INSERTS` 见 `sync_rows.py`。


# ---------------------------------------------------------------- public API


def diff_dataset(
    conn: sqlite3.Connection,
    data: Mapping[str, Any],
    *,
    formula_version: str = FORMULA_VERSION,
) -> DatasetDiff:
    """只读比对：不写库，返回 5 类分类与待写入行。

    派生表只在库里已存在时才比对；不存在就整表按 INSERT 计数，不在比对阶段建表 ——
    建表是 `init_schema` 的职责。
    派生表的 `fetched_at` 是每行末列，比对前先剔除：它每次都变，留着会天天报全表 UPDATE。
    """
    out = DatasetDiff()
    versions = [
        (v.get("version"), v.get("abbr"), v.get("releaseDate")) for v in data.get("versions", [])
    ]
    out.tables["versions"] = _diff_keyed(
        conn, "versions", "SELECT version, abbr, release_date FROM versions ORDER BY version", versions
    )

    songs = list(_songs(data))
    out.tables["songs"] = _diff_keyed(
        conn, "songs",
        "SELECT id, title, artist, category, bpm, debut_version, is_new, is_locked, reading FROM songs ORDER BY id",
        songs,
    )

    sheet_rows, unknown = _sheet_rows(data)
    out.unknown_note_counts = [u for u in unknown if u]
    sheets = _diff_keyed(
        conn, "sheets",
        "SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count, note_designer,"
        " version, release_date, server_ids, is_special, internal_id FROM sheets ORDER BY id",
        sheet_rows,
    )

    known_versions = {row[0] for row in versions}
    known_songs = {row[0] for row in songs}
    for row in sheet_rows:
        sheet_id, song_id, stype, difficulty, _level, _il, _nc, _nd, version = row[:9]
        if song_id not in known_songs:
            sheets.conflicts += 1
            if len(sheets.conflict_samples) < sheets.max_samples:
                sheets.conflict_samples.append(f"孤儿谱面 {sheet_id} → song_id={song_id}")
        if stype not in VALID_TYPES:
            sheets.conflicts += 1
            if len(sheets.conflict_samples) < sheets.max_samples:
                sheets.conflict_samples.append(f"非法 type {sheet_id}={stype}")
        # 宴谱/宴谱2P 的 difficulty 是「【協】」这类标签，不是 BASIC..Re:MAS
        if stype in ("dx", "std") and difficulty not in VALID_DIFFICULTIES:
            sheets.conflicts += 1
            if len(sheets.conflict_samples) < sheets.max_samples:
                sheets.conflict_samples.append(f"非法 difficulty {sheet_id}={difficulty}")
        if version is not None and version not in known_versions:
            sheets.conflicts += 1
            if len(sheets.conflict_samples) < sheets.max_samples:
                sheets.conflict_samples.append(f"版本不在 versions 中 {sheet_id}={version}")
    out.tables["sheets"] = sheets

    aliases = [(a.get("song_id"), a.get("name")) for a in data.get("aliases", [])]
    out.tables["aliases"] = _diff_multiset(
        conn, "aliases", "SELECT song_id, name FROM aliases", aliases
    )

    # 官网 tag id / group_id 是整数，库列是 TEXT（SQLite 亲和性会存成 '1'）：比对前统一成字符串
    tags = [
        (_text(t.get("id")), _loc(t.get("localized_name")), _loc(t.get("localized_description")),
         _text(t.get("group_id")))
        for t in data.get("tags", [])
    ]
    out.tables["tags"] = _diff_keyed(
        conn, "tags", "SELECT id, name, description, group_id FROM tags ORDER BY id", tags
    )

    tag_sheets = [
        (t.get("song_id"), t.get("sheet_id"), t.get("sheet_type"), t.get("sheet_difficulty"),
         _text(t.get("tag_id")))
        for t in data.get("tagSongs", [])
    ]
    out.tables["tag_sheets"] = _diff_multiset(
        conn, "tag_sheets",
        "SELECT song_id, sheet_id, sheet_type, difficulty, tag_id FROM tag_sheets",
        tag_sheets,
    )

    # 派生表：比对主键与内容（存在才比；表不存在时视为空）
    existing = {
        row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    detail = collect_detail_rows(data, formula_version=formula_version)
    # 分服日期表：默认应为空；若库内已按用户指示用全局日期填充，则用同一策略派生以便比对
    if "sheet_server_availability" in existing:
        total = conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0]
        glob = conn.execute(
            "SELECT COUNT(*) FROM sheet_server_availability WHERE source = ?",
            (SERVER_RELEASE_GLOBAL_SOURCE,),
        ).fetchone()[0]
        if total and glob == total:
            detail.server_release = collect_server_release_rows(data)
    detail_rows = {
        "sheet_note_counts": detail.note_counts,
        "sheet_tolerance": detail.tolerance,
        "sheet_level_history": detail.level_history,
        "sheet_server_override": detail.server_override,
        "sheet_server_availability": detail.server_release,
    }
    for table in DETAIL_TABLES:
        name = f"detail:{table}"
        if table not in existing:
            out.tables[name] = TableDiff(name=name, inserted=len(detail_rows[table]))
            continue
        cols, key_idx = _DETAIL_COMPARE[table]
        # collect_detail_rows 的每行末列是 fetched_at（易变），比对时剔除
        source_rows = [tuple(row[:-1]) for row in detail_rows[table]]
        out.tables[name] = _diff_keyed(
            conn, name, f"SELECT {', '.join(cols)} FROM {table}", source_rows, key_idx
        )
    return out


def apply_dataset(conn: sqlite3.Connection, diff: DatasetDiff) -> dict[str, int]:
    """把比对结果写入当前事务（调用方负责 BEGIN / COMMIT / ROLLBACK）。

    只写主表：`detail:` 前缀的派生表跳过，它们由 `load_sheet_details` 走自己的 upsert ——
    两条写入路径混在一起，就再也说不清某一行是谁写的。
    """
    written: dict[str, int] = {}
    for name, table_diff in diff.tables.items():
        if name.startswith("detail:"):
            continue
        sql = _UPSERTS.get(name)
        if sql and table_diff.upserts:
            conn.executemany(sql, table_diff.upserts)
            written[name] = len(table_diff.upserts)
        insert_sql = _INSERTS.get(name)
        if insert_sql and table_diff.inserts:
            conn.executemany(insert_sql, table_diff.inserts)
            written[f"{name}:insert"] = len(table_diff.inserts)
    return written
