"""存储层：装载、查询、别名去重、补丁层与版本判定。

用迷你数据集，不依赖外部文件。
"""

from __future__ import annotations

import sqlite3

import pytest

from miruku.store import db, repo

MINI = {
    "versions": [
        {"version": "CiRCLE PLUS", "abbr": "CP", "releaseDate": "2026-07-01"},
        {"version": "MAGiCAL", "abbr": "MG", "releaseDate": "2026-09-17"},
    ],
    "songs": [
        {
            "id": "dsng_a", "title": "系ぎて", "artist": "x", "category": "c", "bpm": 180,
            "version": "BUDDiES", "isNew": False, "isLocked": False, "reading": "",
            "sheets": [
                {"id": "dsht_a1", "type": "dx", "difficulty": "master", "level": "14+",
                 "internalLevelValue": 14.7, "noteCounts": {"total": 1200},
                 "noteDesigner": "maimai TEAM DX", "serverIds": ["jp", "intl", "usa"],
                 "isSpecial": False, "version": "BUDDiES", "releaseDate": "2024-02-29", "internalId": 1001},
                {"id": "dsht_a2", "type": "dx", "difficulty": "remaster", "level": "15",
                 "internalLevelValue": 15.0, "noteCounts": {"total": 1400},
                 "noteDesigner": "BEYOND THE MEMORiES", "serverIds": ["jp", "intl", "usa", "cn"],
                 "isSpecial": False, "version": "BUDDiES", "releaseDate": "2024-02-29", "internalId": 1002},
            ],
        },
        {
            "id": "dsng_b", "title": "QZKago Requiem", "artist": "y", "category": "c", "bpm": 200,
            "version": "FiNALE", "isNew": False, "isLocked": False, "reading": "",
            "sheets": [
                {"id": "dsht_b1", "type": "std", "difficulty": "master", "level": "14+",
                 "internalLevelValue": 14.8, "noteCounts": {"total": 1105},
                 "noteDesigner": "チャン@DP皆伝", "serverIds": ["jp", "intl", "usa", "cn"],
                 "isSpecial": False, "version": "FiNALE", "releaseDate": "2018-12-18", "internalId": 2001},
                {"id": "dsht_b2", "type": "std", "difficulty": "remaster", "level": "14+",
                 "internalLevelValue": 14.9, "noteCounts": {"total": 1181},
                 "noteDesigner": "Garakuta Scramble!", "serverIds": ["jp", "intl", "usa", "cn"],
                 "isSpecial": True, "version": "FiNALE", "releaseDate": "2019-05-09", "internalId": 2002},
            ],
        },
        {
            "id": "dsng_c", "title": "Pretender", "artist": "z", "category": "c", "bpm": 120,
            "version": "Splash", "isNew": False, "isLocked": False, "reading": "",
            "sheets": [
                {"id": "dsht_c1", "type": "dx", "difficulty": "master", "level": "12+",
                 "internalLevelValue": 12.6, "noteCounts": {"total": 502},
                 "noteDesigner": "-", "serverIds": [],
                 "isSpecial": False, "version": "Splash", "releaseDate": "2020-09-17", "internalId": 3001},
            ],
        },
    ],
    "aliases": [{"song_id": "dsng_b", "name": "白茄子"}, {"song_id": "dsng_b", "name": "茄皇"}],
    "tags": [{"id": "t1", "localized_name": "交互", "localized_description": "", "group_id": "g1"}],
    "tagSongs": [{"song_id": "dsng_b", "sheet_id": "dsht_b1", "sheet_type": "std",
                  "sheet_difficulty": "master", "tag_id": "t1"}],
}


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.load_dataset(c, MINI)
    yield c
    c.close()


def test_load_stats(conn) -> None:
    """装载统计与输入条数一致。"""
    stats = db.dataset_stats(conn)
    assert stats["songs"] == 3
    assert stats["sheets"] == 5
    assert stats["aliases"] == 2
    assert stats["versions"] == 2
    assert stats["tags"] == 1


def test_delisted_and_server_text(conn) -> None:
    """下架谱面的 server_text 是「-」，与「未收录」区分开。"""
    sheets = repo.sheets_of(conn, "Pretender")
    assert len(sheets) == 1
    assert sheets[0].is_delisted is True
    assert sheets[0].server_text == "-"


def test_song_detail_keeps_server_order(conn) -> None:
    """分服字段按固定顺序输出；国服不收录不等于下架。"""
    song = repo.get_song(conn, "系ぎて")
    assert song is not None
    master = [s for s in song.sheets if s.difficulty == "master"][0]  # noqa: RUF015  # 缺失时 IndexError，next() 会变 StopIteration
    assert master.server_text == "jp;intl;usa"
    assert master.playable_cn is False
    assert master.is_delisted is False


def test_level_lookup_excludes_special_by_default(conn) -> None:
    """定数反查默认排除宴谱，显式打开才含。"""
    assert len(repo.sheets_at_level(conn, 14.8)) == 1
    assert len(repo.sheets_at_level(conn, 14.9)) == 0  # 只有宴谱，被排除
    assert len(repo.sheets_at_level(conn, 14.9, include_special=True)) == 1


def test_alias_search(conn) -> None:
    """按别名能查到曲目。"""
    found = repo.find_songs(conn, "白茄子")
    assert found and found[0].title == "QZKago Requiem"


def test_source_duplicate_aliases_are_deduped() -> None:
    """官网 aliases 自带重复对，入库必须按 (song_id, name) 去重。"""
    data = dict(MINI)
    data["aliases"] = [
        {"song_id": "dsng_b", "name": "白茄子"},
        {"song_id": "dsng_b", "name": "白茄子"},
        {"song_id": "dsng_b", "name": "茄皇"},
    ]
    c = db.connect(":memory:")
    db.load_dataset(c, data)
    assert c.execute("SELECT COUNT(*) FROM aliases").fetchone()[0] == 2
    c.close()


def test_alias_unique_constraint_blocks_duplicates(conn) -> None:
    """去重靠表级 UNIQUE 约束：再写重复直接 IntegrityError。"""
    uniques = [r for r in conn.execute("PRAGMA index_list('aliases')") if r[2] == 1]
    assert uniques, "aliases 缺少唯一索引（(song_id, name) 必须唯一）"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO aliases(song_id, name) VALUES (?,?)", ("dsng_b", "白茄子"))


def test_init_schema_has_no_implicit_dml(tmp_path) -> None:
    """建表函数不许夹带 DML：已有重复行不该被 init_schema 悄悄删掉。"""
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.executescript("CREATE TABLE aliases (song_id TEXT NOT NULL, name TEXT NOT NULL);")
    raw.executemany("INSERT INTO aliases VALUES (?,?)", [("a", "x"), ("a", "x"), ("b", "y")])
    raw.commit()
    raw.close()
    c = db.connect(path)
    db.init_schema(c)
    assert c.execute("SELECT COUNT(*) FROM aliases").fetchone()[0] == 3  # 数据原样保留
    # 去重由 load_dataset 的 INSERT OR IGNORE 负责（不是建表函数）
    c.close()


def test_patch_layer_by_sheet(conn) -> None:
    """补丁按 (title, type, difficulty) 命中；重复应用返回 0。"""
    changed = db.apply_cn_patches(conn, [{"title": "系ぎて", "type": "dx", "difficulty": "master", "add": "cn"}])
    assert changed == 1
    master = [s for s in repo.sheets_of(conn, "系ぎて") if s.difficulty == "master"][0]  # noqa: RUF015  # 缺失时 IndexError，next() 会变 StopIteration
    assert master.server_text == "jp;intl;usa;cn"
    # 重复应用同一补丁必须命中 0 行：补丁按当前状态比对，不做增量叠加
    assert db.apply_cn_patches(conn, [{"title": "系ぎて", "type": "dx", "difficulty": "master", "add": "cn"}]) == 0


def test_current_version_from_db(conn) -> None:
    """当前版本取库里上线日最大者。"""
    assert repo.current_version(conn) == "MAGiCAL"


def test_patch_file_parsing(tmp_path) -> None:
    """补丁 YAML 解析成统一结构，字段名固定。"""
    p = tmp_path / "p.yaml"
    p.write_text(
        "patches:\n"
        "  - title: \"A\"\n"
        "    type: dx\n"
        "    difficulty: master\n"
        "    add: cn\n",
        encoding="utf-8",
    )
    got = db.load_patch_file(p)
    assert got == [{"title": "A", "type": "dx", "difficulty": "master", "add": "cn"}]


def test_alias_supplement_import(conn, tmp_path) -> None:
    # MINI 里已含 白茄子/茄皇，这里用一个主库没有的外号
    """补充别名导入后能检索到；重复导入返回 0。"""
    p = tmp_path / "5-alias_supplement.txt"
    p.write_text(
        "### 垃圾桶安魂曲（玩家外号，指 QZKago Requiem）\n"
        "dsht_b1|dsng_b|QZKago Requiem|STD|MASTER|14+|14.8|1105|838|12|191|0|64|チャン@DP皆伝|jp;intl;usa;cn|2018-12-18|FiNALE|N|-|-|-\n",
        encoding="utf-8",
    )
    added = db.load_alias_supplement(conn, p)
    assert added == 1
    assert repo.find_songs(conn, "垃圾桶安魂曲")[0].title == "QZKago Requiem"
    # 再导入必须 0 条：唯一索引挡住重复别名，调用方不必自己先去重
    assert db.load_alias_supplement(conn, p) == 0

def test_patch_can_remove_and_delist(conn) -> None:
    """补丁要支持 remove 与 delist，不能只会 add。"""
    changed = db.apply_cn_patches(conn, [{"title": "QZKago Requiem", "type": "std", "difficulty": "master", "remove": "cn"}])
    assert changed == 1
    sheet = [s for s in repo.sheets_of(conn, "QZKago Requiem") if s.difficulty == "master"][0]  # noqa: RUF015  # 缺失时 IndexError，next() 会变 StopIteration
    assert "cn" not in sheet.server_ids
    changed = db.apply_cn_patches(conn, [{"title": "QZKago Requiem", "type": "std", "difficulty": "master", "delist": True}])
    assert changed == 1
    sheet = [s for s in repo.sheets_of(conn, "QZKago Requiem") if s.difficulty == "master"][0]  # noqa: RUF015  # 缺失时 IndexError，next() 会变 StopIteration
    assert sheet.server_text == "-"
