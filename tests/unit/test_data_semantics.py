"""数据语义：同一种「无」只有一种表示、兜底取值确定、重复行被拦。

覆盖 H15（空串 vs NULL）、H16（`_loc` 兜底）、H7（tag_sheets 唯一）。
"""

from __future__ import annotations

import sqlite3

import pytest

from miruku.store import db
from miruku.store.loader import _loc

MINI = {
    "versions": [{"version": "MAGiCAL", "abbr": "MG", "releaseDate": "2026-09-17"}],
    "songs": [
        {
            "id": "dsng_a", "title": "系ぎて", "artist": "x", "category": "c", "bpm": 180,
            "version": "MAGiCAL", "isNew": False, "isLocked": False, "reading": "",
            "sheets": [
                {"id": "dsht_a1", "type": "dx", "difficulty": "master", "level": "14+",
                 "internalLevelValue": 14.7, "noteCounts": {"total": 1200},
                 "noteDesigner": "-", "serverIds": ["jp"], "isSpecial": False,
                 "version": "MAGiCAL", "releaseDate": "2026-09-17", "internalId": 1},
            ],
        },
        {
            "id": "dsng_b", "title": "Song B", "artist": "y", "category": "c", "bpm": 200,
            "version": "MAGiCAL", "isNew": False, "isLocked": False, "reading": "そんぐびー",
            "sheets": [],
        },
    ],
    "aliases": [],
    "tags": [],
    "tagSongs": [],
}


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.load_dataset(c, MINI)
    yield c
    c.close()


def test_missing_reading_becomes_null(conn) -> None:
    """源里没有 reading 就写 NULL，不写空串：两种「无」会让下游查询各写一套。"""
    rows = dict(conn.execute("SELECT id, reading FROM songs").fetchall())
    assert rows["dsng_a"] is None
    assert rows["dsng_b"] == "そんぐびー"


def test_no_empty_string_reading_survives_load(conn) -> None:
    """装载后库里不存在 reading 为空串的行。"""
    assert conn.execute("SELECT COUNT(*) FROM songs WHERE reading = ''").fetchone()[0] == 0


def test_loc_prefers_chinese_then_english() -> None:
    """语种取值优先级：中文 > 英文；都没有时给空串，不给 None。"""
    assert _loc({"en": "English", "zh-hans": "中文"}) == "中文"
    assert _loc({"en": "English"}) == "English"
    assert _loc(None) == ""


def test_loc_fallback_is_deterministic() -> None:
    """没有已知语种时按键排序取第一个；换 dict 插入序结果必须不变。"""
    value = {"ko": "가", "fr": "fr", "de": "de"}
    assert _loc(value) == "de"                     # 键排序 de < fr < ko
    assert _loc(dict(reversed(list(value.items())))) == "de"   # 换插入序结果不变


def test_tag_sheets_rejects_duplicate_rows(conn) -> None:
    """同一 (song, sheet, tag) 只允许一行；迁移 012 的唯一索引要真的挡住第二次写。"""
    conn.execute("INSERT INTO tag_sheets VALUES ('dsng_a','dsht_a1','dx','master','t1')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO tag_sheets VALUES ('dsng_a','dsht_a1','dx','master','t1')")
