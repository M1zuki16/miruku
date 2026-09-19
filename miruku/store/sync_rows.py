"""dxdata → 行/字段映射层（供 `sync.py` 的增量比对使用）。

保证：纯数据搬运 —— 只把源 JSON 映射成 SQLite 行、维护列顺序与 UPSERT/INSERT SQL，
不碰连接、不写库、不做业务判断。`_DETAIL_COMPARE` 里的列顺序就是 `collect_detail_rows`
产出行的顺序，两边必须一起改：只改一边，比对会拿错列得出「都变了」或「都没变」。

不负责：不决定哪些行要写（那是 `sync.py` 的比对算法与单事务写入），不校验数据质量，
也不判重 —— 源里重复主键在 `sync.py` 里算 `CONFLICT`。
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


def _text(value: Any) -> Any:
    """整数型主键在库里是 TEXT（SQLite 亲和性），比对时统一成字符串。"""
    return None if value is None else str(value)


def _opt_text(value: Any) -> str | None:
    """空串与缺失都归一成 None（与 loader._opt_text 同一处理）。

    不归一的话「没有值」会有 `""` 和 `NULL` 两种表示，比对时天天报假差异。
    """
    text = str(value or "").strip()
    return text or None


# ---------------------------------------------------------------- row builders


def _songs(data: Mapping[str, Any]) -> Iterable[tuple[Any, ...]]:
    # 列顺序对应 `_UPSERTS["songs"]`，两处必须一致。
    # `int(bool(...))` 把 JSON 的 true/false 落成 1/0：库里是 INTEGER，别让 bool 漏进去。
    for song in data.get("songs", []):
        yield (
            song.get("id"), song.get("title"), song.get("artist"), song.get("category"),
            song.get("bpm"), song.get("version"), int(bool(song.get("isNew"))),
            int(bool(song.get("isLocked"))), _opt_text(song.get("reading")),
        )


def _sheet_rows(data: Mapping[str, Any]) -> tuple[list[tuple[Any, ...]], list[str]]:
    """生成谱面行，同时返回物量缺失的谱面 id —— 后者要单独报，不能折成 0。"""
    rows: list[tuple[Any, ...]] = []
    unknown: list[str] = []
    for song in data.get("songs", []):
        for sheet in song.get("sheets") or []:
            counts = sheet.get("noteCounts") or {}
            total = counts.get("total")
            if total is None:
                unknown.append(sheet.get("id"))
            rows.append(
                (
                    # `level` 源里多是 "13+"，偶尔是数字 13；统一 `str`，否则 SQLite 亲和性
                    # 会把 "13" 存成整数，和字符串列比对时永远对不上。
                    sheet.get("id"), song.get("id"), sheet.get("type"), sheet.get("difficulty"),
                    str(sheet.get("level")),
                    float(sheet.get("internalLevelValue")) if sheet.get("internalLevelValue") is not None else None,
                    None if total is None else int(total),
                    sheet.get("noteDesigner") or "-", sheet.get("version"),
                    sheet.get("releaseDate"), ";".join(sheet.get("serverIds") or []),
                    int(bool(sheet.get("isSpecial"))), sheet.get("internalId"),
                )
            )
    return rows, unknown


#: 派生表比对列：`(列名, 主键列下标)`。列顺序与 `collect_detail_rows` 产出的行一致，
#: 末尾的 `fetched_at` 不计（它每次都变，比了等于每行都算 UPDATE）。
_DETAIL_COMPARE: dict[str, tuple[tuple[str, ...], tuple[int, ...]]] = {
    "sheet_note_counts": (
        ("sheet_id", "tap", "hold", "slide", "touch", "break", "total", "source"),
        (0,),
    ),
    "sheet_tolerance": (
        ("sheet_id", "target_rate", "allowed_loss",
         "tap_great", "tap_good", "tap_miss", "hold_great", "hold_good", "hold_miss",
         "slide_great", "slide_good", "slide_miss", "touch_great", "touch_good", "touch_miss",
         "max_break50", "max_break100", "break50_per_tap_great", "formula_version", "source"),
        (0, 1),
    ),
    "sheet_level_history": (("sheet_id", "version", "internal_level", "source"), (0, 1)),
    "sheet_server_override": (
        ("sheet_id", "server", "level", "internal_level", "version", "source"),
        (0, 1),
    ),
    "sheet_server_availability": (
        ("sheet_id", "server", "release_date", "date_kind", "source", "source_url"),
        (0, 1),
    ),
}


#: 主表写库 SQL：一律 `ON CONFLICT ... DO UPDATE`，所以重复跑同一份数据是幂等的。
#: 列顺序必须与对应的 `_songs` / `_sheet_rows` 等行构造器一致。
_UPSERTS: dict[str, str] = {
    "versions": "INSERT INTO versions(version, abbr, release_date) VALUES (?,?,?)"
                " ON CONFLICT(version) DO UPDATE SET abbr=excluded.abbr, release_date=excluded.release_date",
    "songs": "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
             " VALUES (?,?,?,?,?,?,?,?,?)"
             " ON CONFLICT(id) DO UPDATE SET title=excluded.title, artist=excluded.artist,"
             " category=excluded.category, bpm=excluded.bpm, debut_version=excluded.debut_version,"
             " is_new=excluded.is_new, is_locked=excluded.is_locked, reading=excluded.reading",
    "sheets": "INSERT INTO sheets(id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
              " note_designer, version, release_date, server_ids, is_special, internal_id)"
              " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)"
              " ON CONFLICT(id) DO UPDATE SET song_id=excluded.song_id, type=excluded.type,"
              " difficulty=excluded.difficulty, level=excluded.level,"
              " jp_baseline_level=excluded.jp_baseline_level, note_count=excluded.note_count,"
              " note_designer=excluded.note_designer, version=excluded.version,"
              " release_date=excluded.release_date, server_ids=excluded.server_ids,"
              " is_special=excluded.is_special, internal_id=excluded.internal_id",
    "tags": "INSERT INTO tags(id, name, description, group_id) VALUES (?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET name=excluded.name, description=excluded.description,"
            " group_id=excluded.group_id",
}

#: 无主键写法的两张表：`aliases` 与 `tag_sheets` 都有 `UNIQUE` 约束，但
#: `_diff_multiset` 已先用集合去重、只补库里没有的行，所以这里用裸 `INSERT`。
#: 不写 `INSERT OR IGNORE`：撞约束说明上游去重漏了，应当报错，而不是把重复行静默吞掉。
_INSERTS: dict[str, str] = {
    "aliases": "INSERT INTO aliases(song_id, name) VALUES (?,?)",
    "tag_sheets": "INSERT INTO tag_sheets(song_id, sheet_id, sheet_type, difficulty, tag_id) VALUES (?,?,?,?,?)",
}
