"""`store/sync.py` 增量比对：五类分类、空/重复主键的冲突、无主键表与派生表的行为。

冲突只报告不覆盖：写入前先校验，避免把源里的坏行落库。
"""

from __future__ import annotations

import sqlite3

from miruku.store import db, sync, sync_rows

SONG_COLS = "id, title, artist, category, bpm, debut_version, is_new, is_locked, reading"


def _conn() -> sqlite3.Connection:
    """内存库，schema 已建好。"""
    conn = db.connect(":memory:")
    db.init_schema(conn)
    return conn


def _song(sid: str | None, title: str = "曲", version: str = "BUDDiES") -> dict:
    """造一条曲目。reading 用 None，空串是迁移 011 之前的旧表示。"""
    return {
        "id": sid,
        "title": title,
        "artist": "a",
        "category": "maimai",
        "bpm": 120,
        "version": version,
        "isNew": False,
        "isLocked": False,
        "reading": None,   # H15：'无 reading' 的规范表示是 NULL（迁移 011 之后）
        "sheets": [],
    }


def _data(songs: list[dict], *, versions: list[dict] | None = None, aliases: list[dict] | None = None) -> dict:
    """包装成数据集形状。"""
    return {
        "versions": versions or [],
        "songs": songs,
        "aliases": aliases or [],
        "tags": [],
        "tagSongs": [],
    }


def _insert_song(conn: sqlite3.Connection, row: tuple) -> None:
    """把一条曲目直接写进库，作为「库里已有」的一侧。"""
    conn.execute(f"INSERT INTO songs({SONG_COLS}) VALUES (?,?,?,?,?,?,?,?,?)", row)
    conn.commit()


def test_diff_dataset_classifies_insert_update_unchanged_db_only() -> None:
    """四类分类各一条：新增、更新、未变、仅库内。"""
    conn = _conn()
    _insert_song(conn, ("s_same", "曲A", "a", "maimai", 120, "BUDDiES", 0, 0, None))
    _insert_song(conn, ("s_upd", "旧标题", "a", "maimai", 120, "BUDDiES", 0, 0, None))
    _insert_song(conn, ("s_dbonly", "只在库", "a", "maimai", 120, "BUDDiES", 0, 0, None))

    diff = sync.diff_dataset(
        conn,
        _data([_song("s_same", "曲A"), _song("s_upd", "新标题"), _song("s_new", "新曲")]),
    )
    songs = diff.tables["songs"]
    assert (songs.inserted, songs.updated, songs.unchanged, songs.db_only) == (1, 1, 1, 1)
    assert diff.inserted == 1 and diff.updated == 1 and diff.conflicts == 0


def test_diff_keyed_null_or_duplicate_primary_key_becomes_conflict() -> None:
    """空主键与重复主键都归冲突：既不覆盖也不插入。"""
    conn = _conn()
    diff = sync.diff_dataset(conn, _data([_song("dup"), _song("dup"), _song(None)]))
    songs = diff.tables["songs"]
    assert songs.conflicts == 2, "重复主键 1 条 + 空主键 1 条"
    assert songs.inserted == 1
    assert len(songs.conflict_samples) == 2


def test_diff_multiset_only_inserts_missing_rows() -> None:
    """无主键表按多重集比对：缺的插入、已有的不动，不判「仅库内」。"""
    conn = _conn()
    conn.execute("INSERT INTO aliases(song_id, name) VALUES (?, ?)", ("a", "x"))
    conn.commit()

    diff = sync.diff_dataset(
        conn,
        _data([], aliases=[{"song_id": "a", "name": "x"}, {"song_id": "b", "name": "y"}]),
    )
    aliases = diff.tables["aliases"]
    assert (aliases.inserted, aliases.unchanged, aliases.db_only) == (1, 1, 0)


def test_apply_dataset_skips_detail_tables() -> None:
    """写入只碰基础表，派生表交给专门流程回填。"""
    conn = _conn()
    diff = sync.DatasetDiff(
        tables={
            "songs": sync.TableDiff(
                name="songs",
                inserted=1,
                upserts=[("s1", "t", "a", "maimai", 120.0, "BUDDiES", 0, 0, None)],
            ),
            # 派生表只应报告，不应由 apply_dataset 写入
            "detail:sheet_note_counts": sync.TableDiff(name="detail:sheet_note_counts", inserted=5),
        }
    )
    written = sync.apply_dataset(conn, diff)
    assert written == {"songs": 1}
    assert conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM sheet_note_counts").fetchone()[0] == 0


def test_sheet_rows_flags_unknown_note_counts() -> None:
    """缺物量时 note_count 为 None 而不是 0，未知谱面单独报出来。"""
    data = {
        "songs": [
            {
                "id": "s1",
                "sheets": [
                    {
                        "id": "sh_missing",
                        "type": "dx",
                        "difficulty": "master",
                        "level": "13",
                        "internalLevelValue": 13.0,
                        "noteCounts": {},
                        "serverIds": ["jp"],
                    },
                    {
                        "id": "sh_ok",
                        "type": "dx",
                        "difficulty": "expert",
                        "level": "11",
                        "internalLevelValue": 11.0,
                        "noteCounts": {"tap": 1, "total": 10},
                        "serverIds": ["jp"],
                    },
                ],
            }
        ]
    }
    rows, unknown = sync_rows._sheet_rows(data)
    assert unknown == ["sh_missing"]
    assert rows[0][6] is None, "缺物量时 note_count 必须是 None，不能写 0"
    assert rows[1][6] == 10


def test_diff_dataset_conflicts_for_bad_type_difficulty_version() -> None:
    """非法 type、非法 difficulty、版本不在 versions 里，各算一条冲突。"""
    conn = _conn()
    song = _song("s1", version="BUDDiES")

    def _sheet(sheet_id: str, *, stype: str = "dx", difficulty: str = "master", version: str = "BUDDiES") -> dict:
        return {
            "id": sheet_id,
            "type": stype,
            "difficulty": difficulty,
            "level": "13",
            "internalLevelValue": 13.0,
            "noteCounts": {"total": 10},
            "version": version,
            "serverIds": ["jp"],
        }

    # 三种违规各用一个谱面：非法 type、非法 difficulty、版本不在 versions 中
    song["sheets"] = [
        _sheet("sh_bad_type", stype="zzz"),
        _sheet("sh_bad_diff", difficulty="ultra"),
        _sheet("sh_bad_version", version="NOT_A_VERSION"),
    ]
    diff = sync.diff_dataset(
        conn,
        _data([song], versions=[{"version": "BUDDiES", "abbr": "BD", "releaseDate": "2024-02-29"}]),
    )
    sheets = diff.tables["sheets"]
    assert sheets.conflicts == 3, "非法 type / 非法 difficulty / 版本不在 versions 各 1 条"
    assert sheets.inserted == 3
