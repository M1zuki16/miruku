"""dxdata 全量装载、补丁、别名、国服目录与统计。

`miruku.store.db` 的实现模块，门面见 `db.py`。

保证：装载幂等 —— `load_dataset(clear=True)` 先清 6 张主表与 5 张派生表再写，
同一份 dxdata 跑几次结果都一样。各层只动自己那一列：`apply_cn_patches` 只改
`sheets.server_ids`，`load_alias_*` 只改 `aliases`，不会互相覆盖。

不负责：不做增量比对（`sync.py`）、不算分（`miruku/domain/`）、不抓数据（`adapters/`）。
清库时也**不**清 `bindings` / `cn_songs` / `wiki_*` / `df_*` —— 它们不是 dxdata 的产物。
代价是 `cn_songs` 只增不删：换源后旧行会留着，由 `cn_conflicts()` 报告、人工确认。
"""

from __future__ import annotations

import csv
import json
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from miruku.domain.tolerance import FORMULA_VERSION

from .schema import (
    _BASE_TABLES,
    _UPSERT_LEVEL_HISTORY,
    _UPSERT_NOTE_COUNTS,
    _UPSERT_SERVER_OVERRIDE,
    _UPSERT_SERVER_RELEASE,
    _UPSERT_TOLERANCE,
    DETAIL_TABLES,
    SERVER_RELEASE_DEFAULT_URL,
    SERVER_RELEASE_GLOBAL_SOURCE,
    DetailStats,
    _upsert,
    collect_detail_rows,
    collect_server_release_rows,
    detail_table_counts,
    init_schema,
)


@dataclass(frozen=True)
class LoadStats:
    """装载后的行数快照。

    数字是 `COUNT(*)` 的结果，不是写入条数：幂等装载时后者会重复计，前者才是库里真实的行数。
    """

    songs: int
    sheets: int
    aliases: int
    versions: int
    tags: int


def _opt_text(value: Any) -> str | None:
    """空串与缺失都归一成 None（同一种「无」只有一种表示）。"""
    text = str(value or "").strip()
    return text or None


def _opt_float(value: Any) -> float | None:
    """缺失就是 None——不用 0 冒充数值。

    判 `is None` 而不是真值：0.0 是合法浮点，用 `if value` 会把 0 一起吞掉。
    """
    return float(value) if value is not None else None


def _note_total(sheet: Mapping[str, Any]) -> int | None:
    """物量：`noteCounts.total` 缺失写 NULL（不写 0），与 `sync_rows` 路径保持同一编码。"""
    total = (sheet.get("noteCounts") or {}).get("total")
    return int(total) if total is not None else None


def _loc(value: Any) -> str:
    """官网 v1 的 localized_* 是 {zh-hans:..., en:...} 字典；统一取中文再回退。"""
    if isinstance(value, dict):
        for key in ("zh-hans", "zh-Hans", "zh", "en", "ja"):
            if key in value:
                return str(value[key])
        # 兜底按**键排序**取第一个，不依赖 dict 插入序（换源/换字段顺序不再静默改值）
        for key in sorted(value):
            return str(value[key])
        return ""
    return str(value or "")


def load_dataset(conn: sqlite3.Connection, data: dict[str, Any], *, clear: bool = True) -> LoadStats:
    """把 dxdata（dict）装进 SQLite。幂等：默认先清空。

    `clear=True` 只清 6 张主表与 5 张派生表（见 `_BASE_TABLES` / `DETAIL_TABLES`）；
    绑定、国服目录、百科与 `df_*` 不在其中。`clear=False` 时旧行会留下，
    所以「换快照必须重新建库」这件事是调用方要保证的。
    """
    init_schema(conn)
    if clear:
        for table in (*_BASE_TABLES, *DETAIL_TABLES):
            conn.execute(f"DELETE FROM {table}")

    versions = data.get("versions", [])
    conn.executemany(
        "INSERT OR REPLACE INTO versions(version, abbr, release_date) VALUES (?,?,?)",
        [(v.get("version"), v.get("abbr"), v.get("releaseDate")) for v in versions],
    )

    song_rows = []
    sheet_rows = []
    alias_rows = []
    for song in data.get("songs", []):
        song_rows.append(
            (
                song.get("id"), song.get("title"), song.get("artist"), song.get("category"),
                song.get("bpm"), song.get("version"), int(bool(song.get("isNew"))),
                int(bool(song.get("isLocked"))), _opt_text(song.get("reading")),
            )
        )
        for sheet in song.get("sheets", []):
            sheet_rows.append(
                (
                    sheet.get("id"), song.get("id"), sheet.get("type"), sheet.get("difficulty"),
                    str(sheet.get("level")), _opt_float(sheet.get("internalLevelValue")),
                    _note_total(sheet),
                    sheet.get("noteDesigner") or "-", sheet.get("version"),
                    sheet.get("releaseDate"), ";".join(sheet.get("serverIds") or []),
                    int(bool(sheet.get("isSpecial"))), sheet.get("internalId"),
                )
            )
    conn.executemany(
        "INSERT OR REPLACE INTO songs VALUES (?,?,?,?,?,?,?,?,?)", song_rows
    )
    conn.executemany(
        "INSERT OR REPLACE INTO sheets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", sheet_rows
    )

    # 官网 aliases[] 自带重复对（2,095 行 / 2,019 对）→ 入库按 (song_id, name) 去重
    seen_alias: set[tuple[Any, Any]] = set()
    for alias in data.get("aliases", []):
        key = (alias.get("song_id"), alias.get("name"))
        if key in seen_alias:
            continue
        seen_alias.add(key)
        alias_rows.append(key)
    conn.executemany("INSERT OR IGNORE INTO aliases(song_id, name) VALUES (?,?)", alias_rows)

    tags = data.get("tags", [])
    conn.executemany(
        "INSERT OR REPLACE INTO tags VALUES (?,?,?,?)",
        [(t.get("id"), _loc(t.get("localized_name")), _loc(t.get("localized_description")), t.get("group_id")) for t in tags],
    )
    conn.executemany(
        "INSERT INTO tag_sheets VALUES (?,?,?,?,?)",
        [
            (t.get("song_id"), t.get("sheet_id"), t.get("sheet_type"), t.get("sheet_difficulty"), t.get("tag_id"))
            for t in data.get("tagSongs", [])
        ],
    )
    conn.commit()
    return LoadStats(
        songs=conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0],
        sheets=conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0],
        aliases=conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0],
        versions=conn.execute("SELECT COUNT(*) FROM versions").fetchone()[0],
        tags=conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0],
    )


def load_sheet_details(
    conn: sqlite3.Connection,
    data: dict[str, Any],
    *,
    formula_version: str = FORMULA_VERSION,
    fetched_at: str | None = None,
) -> DetailStats:
    """回填 5 张派生表，幂等：`INSERT ... ON CONFLICT DO UPDATE`。

    只写 API 显式给出的值：
    - `noteCounts.total` 缺失的谱面不写物量、也不生成分数线（标 `unavailable`）；
    - `touch` 缺失按 0（STD 没有 TOUCH，不是未知）；
    - `sheet_server_availability` 在这个函数里不写——源里没有分服日期（要写只能用
      `backfill_server_release()` 并标 `date_kind='global_proxy'`）；
    - `multiverInternalLevelValue` 只写显式值，不造"未收录/无定数"行。

    物量分解之和与 `total` 不一致、或定数历史里的版本不在 `versions` 表时直接抛
    `ValueError` 拒绝写入：这两种都说明源数据坏了，写进去只会让下游算出看起来合理的错数。
    """
    rows = collect_detail_rows(data, formula_version=formula_version, fetched_at=fetched_at)
    if rows.mismatch:
        raise ValueError(
            f"物量分解之和与 total 不一致，拒绝写入：{rows.mismatch[:5]}（共 {len(rows.mismatch)} 张）"
        )
    known_versions = {row[0] for row in conn.execute("SELECT version FROM versions")}
    missing_versions = sorted({row[1] for row in rows.level_history} - known_versions)
    if missing_versions:
        raise ValueError(f"定数历史里的版本不在 versions 表：{missing_versions[:5]}")
    _upsert(conn, _UPSERT_NOTE_COUNTS, rows.note_counts)
    _upsert(conn, _UPSERT_TOLERANCE, rows.tolerance)
    _upsert(conn, _UPSERT_LEVEL_HISTORY, rows.level_history)
    _upsert(conn, _UPSERT_SERVER_OVERRIDE, rows.server_override)

    counts = detail_table_counts(conn)
    return DetailStats(
        note_counts=counts["sheet_note_counts"],
        tolerance=counts["sheet_tolerance"],
        level_history=counts["sheet_level_history"],
        server_override=counts["sheet_server_override"],
        server_release=counts["sheet_server_availability"],
        unavailable=rows.unavailable,
    )


def backfill_server_release(
    conn: sqlite3.Connection,
    data: Mapping[str, Any],
    *,
    source: str = SERVER_RELEASE_GLOBAL_SOURCE,
    source_url: str = SERVER_RELEASE_DEFAULT_URL,
    fetched_at: str | None = None,
) -> int:
    """把全局 `releaseDate` 按 `serverIds` 复制进 `sheet_server_availability`。

    注意：**这不是「某服上线日」**。dxdata 每张谱面只有一个全局日期（日服/全局），
    站点上切换服务器也不改变它。默认不调用本函数（表保持 0 行）。

    只有在用户**明确要求**「以网页全局日期填充分服日期」时才使用：每行都写
    `source` / `source_url` / `fetched_at` 以便追溯，查询侧必须说明它是全局日期。
    只为 `serverIds` 里真实可游玩的服务器写行；下架（`serverIds == []`）不写 ——
    下架谱面没有上线日可言，写一行 0 行日期只会让人以为它在某服上线过。
    """
    rows = collect_server_release_rows(
        data, source=source, source_url=source_url, fetched_at=fetched_at
    )
    _upsert(conn, _UPSERT_SERVER_RELEASE, rows)
    return len(rows)


def apply_cn_patches(
    conn: sqlite3.Connection, patches: Iterable[dict[str, Any]], *, commit: bool = True
) -> int:
    """应用国服收录补丁，返回实际改动的行数。

    支持三种动作（按优先级）：
    - `delist: true`：整格置空 = 全服下架；
    - `remove: cn`：从收录里删掉某服（"只加不减"的补丁会出错，必须有减法）；
    - `add: cn`：追加某服。

    patch 形如：{"title": "...", "type": "dx", "difficulty": "master", "add": "cn"}
    定位用 `(title, type, difficulty)` 三元组而不是曲名整体替换：同名曲会一起被改，
    这是 `docs/data.md §4.6` 定下的规则。结果没变就不写库（幂等），
    所以 `changed == 0` 说明补丁已是 no-op，源端自己带上了这个收录。
    """
    changed = 0
    for p in patches:
        rows = conn.execute(
            "SELECT id, server_ids FROM sheets WHERE song_id = (SELECT id FROM songs WHERE title = ?)"
            " AND type = ? AND difficulty = ?",
            (p["title"], p["type"], p["difficulty"]),
        ).fetchall()
        for row in rows:
            servers = [s for s in (row["server_ids"] or "").split(";") if s]
            if p.get("delist"):
                new = []
            elif p.get("remove"):
                new = [s for s in servers if s != p["remove"]]
            else:
                add = p.get("add", "cn")
                new = servers if add in servers else [*servers, add]
            if new == servers:
                continue
            conn.execute("UPDATE sheets SET server_ids=? WHERE id=?", (";".join(new), row["id"]))
            changed += 1
    if commit:
        conn.commit()
    return changed


def load_patch_file(path: Path) -> list[dict[str, Any]]:
    """极简 YAML 读取（只支持本仓库补丁文件的扁平结构），无第三方依赖。

    只认 `- key: value` 这一层。写成嵌套结构不会报错，只会读成空值或把字段丢掉，
    所以补丁文件保持扁平，别为了少写几行破例。
    末尾按 `title` / `type` / `difficulty` 过滤：缺字段的条目当作没写，不做部分应用。
    """
    if not path.exists():
        return []
    patches: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("- "):
            if current:
                patches.append(current)
            current = {}
            line = line.lstrip()[2:]
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        current[key.strip()] = value.strip().strip('"').strip("'")
    if current:
        patches.append(current)
    return [p for p in patches if p.get("title") and p.get("type") and p.get("difficulty")]


def load_alias_corpus(conn: sqlite3.Connection, path: Path, *, commit: bool = True) -> int:
    """把自有别名语料（`data/aliases/aliases.csv`）并入 aliases 表。

    语料随仓库提交，每一行都带 `source` 列，来源有三类：官网数据集的别名（site）、
    包内补充表（rules-5-alias-supplement）、早期手工整理的别名（manual-2026-11-27）。

    对齐方式：两边 song id 体系不同，按**曲名**对齐；与 `aliases(song_id, name)` 唯一索引配合，
    重复装载不改变结果（幂等）。已有但 `source` 为空的行（迁移前入库的老数据）本次一并补出处。
    返回值只算新增条数，补 source 的那些不计入。
    """
    if not path.exists():
        return 0
    title_to_id = {r["title"]: r["id"] for r in conn.execute("SELECT id, title FROM songs")}
    existing = {(r["song_id"], r["name"]) for r in conn.execute("SELECT song_id, name FROM aliases")}
    #: 已有行若 source 为空（迁移前入库的老数据），本次一并补出处
    missing_src = {
        (r["song_id"], r["name"])
        for r in conn.execute("SELECT song_id, name FROM aliases WHERE source IS NULL")
    }
    rows: list[tuple[str, str, str | None, str | None]] = []
    provenance: list[tuple[str | None, str | None, str, str]] = []
    with path.open(encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            # 曲名不做 strip：库里有曲名本身就是全角空格（`\u3000`）的真实条目，
            # 精确匹配才不会漏。
            title = rec.get("title") or ""
            name = (rec.get("alias") or "").strip()
            if not title or not name:
                continue
            song_id = title_to_id.get(title)
            if not song_id:
                continue
            source = (rec.get("source") or "").strip() or None
            added_at = (rec.get("added_at") or "").strip() or None
            if (song_id, name) in existing:
                if (song_id, name) in missing_src:
                    provenance.append((source, added_at, song_id, name))
                continue
            existing.add((song_id, name))
            rows.append((song_id, name, source, added_at))
    if rows:
        conn.executemany(
            "INSERT OR IGNORE INTO aliases(song_id, name, source, added_at) VALUES (?,?,?,?)", rows
        )
    if provenance:
        conn.executemany(
            "UPDATE aliases SET source = ?, added_at = ? WHERE song_id = ? AND name = ?", provenance
        )
    if commit and (rows or provenance):
        conn.commit()
    return len(rows)


def alias_corpus_stats(path: Path) -> dict[str, int]:
    """按 source 统计语料行数（报告/自检用；文件缺失返回空 dict）。"""
    if not path.exists():
        return {}
    stats: dict[str, int] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            source = (rec.get("source") or "unknown").strip()
            stats[source] = stats.get(source, 0) + 1
    return stats


def load_cn_catalog(conn: sqlite3.Connection, path: Path) -> int:
    """国服曲库（CrazyKidCN/maimaiDX-CN-songs-database）→ `cn_songs` 表。

    只提供「国服版本」维度（舞萌DX 2021/2022/…），不写收录：alt 库可能滞后，
    它与官网收录的冲突由 `cn_conflicts()` 单独报告，不自动改 server_ids。
    """
    if not path.exists():
        return 0
    # TODO(ask): alt_maidata.json 只有版本名、没有国服上线日期；
    # 拿到官方公告/接口后再补 cn_release_date 列（当前不臆造日期）。
    alt = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(alt, list):
        return 0
    title_to_id = {r["title"]: r["id"] for r in conn.execute("SELECT id, title FROM songs")}
    rows = []
    for a in alt:
        sid = title_to_id.get(a.get("title"))
        ver = (a.get("version") or "").strip()
        if sid and ver:
            rows.append((sid, ver))
    if rows:
        conn.executemany("INSERT OR REPLACE INTO cn_songs(song_id, cn_version) VALUES (?, ?)", rows)
        conn.commit()
    return len(rows)


def cn_conflicts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """alt 说国服有、但官网收录里完全没有 cn 的歌（只报告，供人工确认）。"""
    rows = conn.execute(
        "SELECT s.title, c.cn_version FROM cn_songs c JOIN songs s ON s.id = c.song_id "
        "WHERE NOT EXISTS (SELECT 1 FROM sheets sh WHERE sh.song_id = c.song_id AND sh.server_ids LIKE '%cn%')"
    ).fetchall()
    return [{"title": r["title"], "cn_version": r["cn_version"]} for r in rows]


def load_alias_supplement(conn: sqlite3.Connection, path: Path, *, commit: bool = True) -> int:
    """把 kb/5-alias_supplement.txt 的「外号 → 标准曲名」并入 aliases 表。

    格式：`### <别名>（说明…）`，其后的 dsht_ 行第 3 列为标准曲名。
    用于补主库别名表里没有的社区外号（如 白茄子 → QZKago Requiem）。
    """
    if not path.exists():
        return 0
    added = 0
    alias: str | None = None
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if line.startswith("### "):
            head = line[4:].split("（")[0].strip()
            alias = head or None
            continue
        if alias and line.startswith("dsht_"):
            fields = line.split("|")
            if len(fields) >= 3:
                title = fields[2]
                sid = conn.execute("SELECT id FROM songs WHERE title = ?", (title,)).fetchone()
                if sid:
                    exists = conn.execute(
                        "SELECT 1 FROM aliases WHERE song_id = ? AND name = ?", (sid["id"], alias)
                    ).fetchone()
                    if not exists:
                        conn.execute("INSERT OR IGNORE INTO aliases(song_id, name) VALUES (?,?)", (sid["id"], alias))
                        added += 1
            alias = None
    if commit:
        conn.commit()
    return added


def dataset_stats(conn: sqlite3.Connection) -> dict[str, int]:
    """用于一致性断言的行数统计。

    键名是对外契约：`scripts/verify_dataset.py` 按 `EXPECT_SITE` 逐项比对，
    `tests/unit/test_store.py` 也按名字取值。加键可以，改键名等于把检查悄悄关掉。
    """
    q = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
    return {
        "songs": q("SELECT COUNT(*) FROM songs"),
        "sheets": q("SELECT COUNT(*) FROM sheets"),
        "aliases": q("SELECT COUNT(*) FROM aliases"),
        "versions": q("SELECT COUNT(*) FROM versions"),
        "tags": q("SELECT COUNT(*) FROM tags"),
        "delisted": q("SELECT COUNT(*) FROM sheets WHERE server_ids=''"),
        "special": q("SELECT COUNT(*) FROM sheets WHERE is_special=1"),
        "lv_15_0": q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level=15.0"),
        "lv_14_9": q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level=14.9"),
        "lv_14_8": q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level=14.8"),
        "lv_14_7_nonspecial": q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level=14.7 AND is_special=0"),
        "lv_14_6_nonspecial": q("SELECT COUNT(*) FROM sheets WHERE jp_baseline_level=14.6 AND is_special=0"),
        "cn_4": q("SELECT COUNT(*) FROM sheets WHERE server_ids='jp;intl;usa;cn'"),
        "cn_3": q("SELECT COUNT(*) FROM sheets WHERE server_ids='jp;intl;usa'"),
    }


def server_counts(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """按 `server_ids` 原串分组的谱面数，降序；空串显示为 `-`（全服下架）。

    分组键是原串而不是集合：`jp;cn` 与 `cn;jp` 会分成两行。要按集合统计得先规范化再 group。
    """
    rows = conn.execute("SELECT server_ids, COUNT(*) c FROM sheets GROUP BY server_ids ORDER BY c DESC")
    return [(r["server_ids"] or "-", r["c"]) for r in rows]
