"""派生表：物量分解、容差分数线、定数历史、分服覆盖与分服日期。

公式与样本取自站点 `/tolerance`（系ぎて DX MASTER 862/59/73/118/88，total 1200）。
"""

from __future__ import annotations

import pytest

from miruku.domain import tolerance
from miruku.store import db

XIGITE = {"tap": 862, "hold": 59, "slide": 73, "touch": 118, "break": 88, "total": 1200}

MINI = {
    "versions": [
        {"version": "BUDDiES", "abbr": "BD", "releaseDate": "2024-02-29"},
        {"version": "BUDDiES PLUS", "abbr": "BP", "releaseDate": "2024-09-17"},
    ],
    "songs": [
        {
            "id": "dsng_a", "title": "系ぎて", "artist": "rintaro soma", "category": "maimai",
            "bpm": 88, "version": "BUDDiES", "isNew": False, "isLocked": False, "reading": "",
            "sheets": [
                {"id": "dsht_a1", "type": "dx", "difficulty": "master", "level": "14+",
                 "internalLevelValue": 14.7, "noteCounts": dict(XIGITE),
                 "noteDesigner": "maimai TEAM DX", "serverIds": ["jp", "intl", "usa", "cn"],
                 "isSpecial": False, "version": "BUDDiES", "releaseDate": "2024-02-29", "internalId": 1001,
                 "multiverInternalLevelValue": {"BUDDiES": 14.8, "BUDDiES PLUS": 14.8},
                 "serverOverrides": {"cn": {"levelValue": 14.7}, "intl": {"levelValue": 14.7}}},
                {"id": "dsht_a2", "type": "std", "difficulty": "master", "level": "13",
                 "internalLevelValue": 13.4,
                 "noteCounts": {"tap": 452, "hold": 30, "slide": 84, "break": 33, "total": 599},
                 "noteDesigner": "-", "serverIds": ["jp"],
                 "isSpecial": False, "version": "BUDDiES", "releaseDate": "2024-02-29", "internalId": 1002},
                {"id": "dsht_a3", "type": "dx", "difficulty": "basic", "level": "3",
                 "internalLevelValue": 3.0, "noteCounts": {},
                 "noteDesigner": "-", "serverIds": ["jp"], "isSpecial": False,
                 "version": "BUDDiES", "releaseDate": "2024-02-29", "internalId": 1003},
            ],
        }
    ],
    "aliases": [],
    "tags": [],
    "tagSongs": [],
}


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.load_dataset(c, MINI)
    db.load_sheet_details(c, MINI)
    yield c
    c.close()


def test_formula_matches_page_sample_100_5() -> None:
    """100.5% 档与页面样本逐格相等：允许失误 0.5 与四类 great/good/miss 都要对上。"""
    row = tolerance.compute_tolerance(XIGITE, 100.5)
    assert row is not None
    assert row["allowed_loss"] == pytest.approx(0.5)
    assert (row["tap_great"], row["tap_good"], row["tap_miss"]) == (43, 17, 8)
    assert (row["hold_great"], row["hold_good"], row["hold_miss"]) == (21, 8, 4)
    assert (row["slide_great"], row["slide_good"], row["slide_miss"]) == (14, 5, 2)
    assert (row["touch_great"], row["touch_good"], row["touch_miss"]) == (43, 17, 8)
    assert (row["max_break50"], row["max_break100"]) == (88, 88)
    assert row["break50_per_tap_great"] == pytest.approx(4.01, abs=5e-3)


def test_formula_min_clamps_99() -> None:
    """99% 档 HOLD/TOUCH 被 min(物量, …) 截断；省掉 min 会算出超过物量的失误数。"""
    row = tolerance.compute_tolerance(XIGITE, 99.0)
    assert row is not None
    assert (row["tap_great"], row["tap_good"], row["tap_miss"]) == (175, 70, 35)
    assert (row["hold_great"], row["hold_good"], row["hold_miss"]) == (59, 35, 17)
    assert (row["slide_great"], row["slide_good"], row["slide_miss"]) == (58, 23, 11)
    assert (row["touch_great"], row["touch_good"], row["touch_miss"]) == (118, 70, 35)


def test_missing_total_is_unavailable_not_zero() -> None:
    """缺 total 时返回 None，不能当 0 算出「允许失误 0」。"""
    assert tolerance.normalize_note_counts({}) is None
    assert tolerance.normalize_note_counts(None) is None
    assert tolerance.normalize_note_counts({"tap": 10}) is None
    assert tolerance.compute_tolerance({}, 99.0) is None
    assert tolerance.compute_tolerance(None, 100.0) is None


def test_touch_missing_is_zero_not_unknown() -> None:
    """缺 touch 分项记 0（这张谱本来没有 touch），与「整张缺物量」区分开。"""
    nc = tolerance.normalize_note_counts({"tap": 1, "hold": 2, "slide": 3, "break": 4, "total": 10})
    assert nc is not None and nc["touch"] == 0
    row = tolerance.compute_tolerance(nc, 100.0)
    assert row is not None
    assert row["touch_great"] == 0


def test_detail_tables_exist_with_indexes(conn) -> None:
    """五张派生表与各自索引都要建出来，缺表和缺索引是两回事。"""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for table in db.DETAIL_TABLES:
        assert table in tables
    indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    for idx in (
        "idx_note_counts_total", "idx_tolerance_target", "idx_level_history_version",
        "idx_server_override_server", "idx_server_avail_server",
    ):
        assert idx in indexes


def test_detail_counts(conn) -> None:
    """各表行数与样本一致；缺 total 的谱面不写，分服日期表保持为空。"""
    counts = db.detail_table_counts(conn)
    assert counts["sheet_note_counts"] == 2          # dsht_a3 缺 total，不写
    assert counts["sheet_tolerance"] == 2 * 6        # 每张 6 档
    assert counts["sheet_level_history"] == 2        # 系ぎて DX 两个版本显式定数
    assert counts["sheet_server_override"] == 2      # cn / intl
    assert counts["sheet_server_availability"] == 0       # 源无分服日期


def test_note_counts_sum_equals_total(conn) -> None:
    """物量分项之和必须等于 total，逐张核对。"""
    bad = conn.execute(
        "SELECT sheet_id FROM sheet_note_counts"
        " WHERE tap + hold + slide + touch + \"break\" <> total"
    ).fetchall()
    assert bad == []


def test_missing_total_has_no_rows(conn) -> None:
    """缺 total 的谱面在物量表与容差表里都不能有行，避免留下半张谱。"""
    assert conn.execute("SELECT COUNT(*) FROM sheet_note_counts WHERE sheet_id='dsht_a3'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM sheet_tolerance WHERE sheet_id='dsht_a3'").fetchone()[0] == 0


def test_std_has_no_touch_note(conn) -> None:
    """STD 谱面的 touch 物量为 0。"""
    row = conn.execute("SELECT touch FROM sheet_note_counts WHERE sheet_id='dsht_a2'").fetchone()
    assert row is not None and row[0] == 0


def test_tolerance_formula_version_and_source(conn) -> None:
    """容差行带公式版本与 source=derived，算法改了能回溯。"""
    rows = conn.execute("SELECT formula_version, source FROM sheet_tolerance").fetchall()
    assert rows and all(r[0] for r in rows)
    assert {r[1] for r in rows} == {"derived"}


def test_server_override_values(conn) -> None:
    """分服覆盖只写真有差异的服（cn / intl），值取样本定数。"""
    rows = conn.execute(
        "SELECT server, level, internal_level, version FROM sheet_server_override ORDER BY server"
    ).fetchall()
    assert [r[0] for r in rows] == ["cn", "intl"]
    assert all(r[2] == 14.7 for r in rows)


def test_server_release_never_filled(conn) -> None:
    """分服日期表默认为空：源里没有分服上线日，不许用别的日期凑。"""
    db.load_sheet_details(conn, MINI)  # 源里没有分服日期，重复装载也不能冒出日期行
    assert conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0] == 0


def test_backfill_server_release_copies_global_date(conn) -> None:
    """把全局日期复制到可游玩服时，source、source_url、fetched_at 必须齐全，能追到来源。"""
    written = db.backfill_server_release(
        conn, MINI, source_url="https://example.test/api", fetched_at="2026-12-04T00:00:00Z"
    )
    # MINI: dsht_a1 jp,intl,usa,cn（4）+ dsht_a2 jp（1）+ dsht_a3 jp（1）
    assert written == 6
    assert conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0] == 6
    assert conn.execute(
        "SELECT COUNT(*) FROM sheet_server_availability WHERE source IS NULL OR source_url IS NULL"
    ).fetchone()[0] == 0
    row = conn.execute(
        "SELECT release_date, source, source_url FROM sheet_server_availability"
        " WHERE sheet_id='dsht_a1' AND server='cn'"
    ).fetchone()
    assert tuple(row) == ("2024-02-29", "global-releaseDate", "https://example.test/api")


def test_backfill_server_release_idempotent(conn) -> None:
    """同一份数据回填两次，写出行数相同。"""
    db.backfill_server_release(conn, MINI)
    first = conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0]
    db.backfill_server_release(conn, MINI)
    second = conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0]
    assert first == second == 6


def test_backfill_server_release_skips_delisted(conn) -> None:
    """下架谱面（serverIds 为空）不写分服日期。"""
    data = {
        "versions": MINI["versions"],
        "songs": [{"id": "dsng_x", "title": "x", "sheets": [
            {"id": "dsht_x", "type": "dx", "difficulty": "master", "level": "1",
             "internalLevelValue": 1.0, "releaseDate": "2020-01-01", "serverIds": [],
             "noteCounts": {"tap": 1, "hold": 0, "slide": 0, "touch": 0, "break": 0, "total": 1}},
        ]}],
        "aliases": [], "tags": [], "tagSongs": [],
    }
    assert db.backfill_server_release(conn, data) == 0
    assert conn.execute("SELECT COUNT(*) FROM sheet_server_availability").fetchone()[0] == 0


def test_load_details_is_idempotent(conn) -> None:
    """重复装载派生表，各表行数不变。"""
    before = db.detail_table_counts(conn)
    db.load_sheet_details(conn, MINI)
    db.load_sheet_details(conn, MINI)
    assert db.detail_table_counts(conn) == before


def test_sum_mismatch_refuses_to_write(conn) -> None:
    """物量分项之和与 total 不符时抛错，拒绝写入。"""
    bad = {
        "versions": MINI["versions"],
        "songs": [{"id": "dsng_x", "title": "x", "sheets": [
            {"id": "dsht_x", "type": "dx", "difficulty": "master", "level": "1",
             "internalLevelValue": 1.0, "noteCounts": {"tap": 1, "hold": 0, "slide": 0, "break": 0, "total": 99},
             "serverIds": [], "version": "BUDDiES"}
        ]}],
        "aliases": [], "tags": [], "tagSongs": [],
    }
    with pytest.raises(ValueError):
        db.load_sheet_details(conn, bad)


def test_load_dataset_clears_detail_tables() -> None:
    """重新装载数据集会清空派生表，旧谱面不能残留。"""
    c = db.connect(":memory:")
    db.load_dataset(c, MINI)
    db.load_sheet_details(c, MINI)
    assert db.detail_table_counts(c)["sheet_note_counts"] == 2
    db.load_dataset(c, MINI)  # clear=True 时派生表也清空，避免旧行残留
    assert db.detail_table_counts(c)["sheet_note_counts"] == 0
    c.close()
