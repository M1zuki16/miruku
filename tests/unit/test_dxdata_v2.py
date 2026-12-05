"""dxdata v2（GitHub 源）转换：ID 生成、分服映射、别名、体检与压缩格式默认值。

离线，不下载。
"""

from __future__ import annotations

import json

from miruku.store.dxdata_v2 import convert_v2, health, song_id_of

MINI_V2 = {
    "updateTime": "2026-12-03T04:03:05Z",
    "versions": [
        {"version": "CiRCLE PLUS", "abbr": "CP", "releaseDate": "2026-07-01"},
        {"version": "MAGiCAL", "abbr": "MG", "releaseDate": "2026-09-17"},
    ],
    "songs": [
        {
            "songId": "系ぎて", "title": "系ぎて", "artist": "x", "category": "c", "bpm": 88,
            "isNew": True, "isLocked": False, "searchAcronyms": ["tsunagite", "玉玉症"],
            "sheets": [
                {"type": "dx", "difficulty": "master", "level": "14+", "internalLevelValue": 14.7,
                 "noteCounts": {"total": 1200}, "noteDesigner": "-", "internalId": 1001,
                 "regions": {"jp": True, "intl": True, "usa": True, "cn": True},
                 "isSpecial": False, "version": "MAGiCAL", "releaseDate": "2026-09-17"},
            ],
        }
    ],
}


def test_song_id_is_deterministic_and_ids_stable() -> None:
    """song_id 由内容派生：同一输入两次得到同一个 sg_ 开头的 ID。"""
    a = song_id_of(MINI_V2["songs"][0])
    b = song_id_of(MINI_V2["songs"][0])
    assert a == b and a.startswith("sg_")


def test_convert_maps_regions_to_server_ids_in_order() -> None:
    """regions 按 jp/intl/usa/cn 固定顺序映射成 serverIds，字段名沿用 v1。"""
    data = convert_v2(MINI_V2)
    sheet = data["songs"][0]["sheets"][0]
    assert sheet["serverIds"] == ["jp", "intl", "usa", "cn"]
    assert sheet["id"].startswith("sh_") and len(sheet["id"]) > 3
    assert sheet["internalLevelValue"] == 14.7
    assert sheet["noteCounts"]["total"] == 1200


def test_ids_are_unique_even_when_internal_id_repeats() -> None:
    """v2 的 internalId 会跨歌复用，谱面 ID 必须由 (song, type, difficulty) 生成，否则互相覆盖。"""
    v2 = json.loads(json.dumps(MINI_V2))
    dup = json.loads(json.dumps(MINI_V2["songs"][0]))
    dup["title"] = "另一首歌"
    dup["artist"] = "y"
    for s in dup["sheets"]:
        s["internalId"] = 1001  # 与上一首复用同一 internalId
    v2["songs"].append(dup)
    data = convert_v2(v2)
    ids = [s["id"] for song in data["songs"] for s in song["sheets"]]
    assert len(ids) == len(set(ids)) == 2


def test_convert_maps_aliases_from_search_acronyms() -> None:
    """别名字段取自 searchAcronyms，全部搬运。"""
    data = convert_v2(MINI_V2)
    names = {a["name"] for a in data["aliases"]}
    assert names == {"tsunagite", "玉玉症"}


def test_convert_sets_updated_at_from_update_time() -> None:
    """updatedAt 取自源 updateTime，用于标注快照日期。"""
    data = convert_v2(MINI_V2)
    assert data["updatedAt"].startswith("2026-12-03")


def test_health_warns_when_current_version_pool_is_small() -> None:
    """当前版本池子只有 1 张谱面时必须告警：上限会因此失真。"""
    data = convert_v2(MINI_V2)
    h = health(data)
    assert h["songs"] == 1 and h["sheets"] == 1
    assert h["current_version"] == "MAGiCAL"
    assert h["warnings"], "当前版本只有 1 张谱面时应告警"


def test_health_ok_for_big_pool() -> None:
    """池子够大时不产生告警。"""
    v2 = json.loads(json.dumps(MINI_V2))
    sheets = []
    for i in range(60):
        sheets.append({
            "type": "dx", "difficulty": "master", "level": "14", "internalLevelValue": 14.0,
            "noteCounts": {"total": 900}, "noteDesigner": "-", "internalId": 2000 + i,
            "regions": {"jp": True, "intl": False, "usa": False, "cn": False},
            "isSpecial": False, "version": "MAGiCAL", "releaseDate": "2026-09-17",
        })
    v2["songs"][0]["sheets"] = sheets
    h = health(convert_v2(v2))
    assert h["current_version_sheets"] == 60
    assert not h["warnings"]

def test_convert_compact_fills_defaults() -> None:
    """压缩格式的默认值：版本继承歌曲、serverIds 缺省四服全开、显式 [] 表示下架。"""
    from miruku.store.dxdata_v2 import convert_compact

    data = {
        "updatedAt": "2026-12-03T00:00:00Z",
        "versions": [{"version": "V", "releaseDate": "2026-01-01"}],
        "songs": [{
            "id": "s1", "title": "T", "artist": "A", "version": "V", "bpm": 200,
            "sheets": [
                {"id": "h1", "type": "dx", "difficulty": "master", "level": "13",
                 "internalLevelValue": 13.1, "noteCounts": {}, "noteDesigner": "-", "isSpecial": True},
                {"id": "h2", "type": "dx", "difficulty": "basic", "level": "5",
                 "internalLevelValue": 5.0, "serverIds": []},
            ],
        }],
    }
    v1 = convert_compact(data)
    song = v1["songs"][0]
    assert song["id"] == "s1" and song["version"] == "V"
    assert song["sheets"][0]["version"] == "V"
    assert song["sheets"][0]["serverIds"] == ["jp", "intl", "usa", "cn"]
    assert song["sheets"][0]["isSpecial"] is True
    assert song["sheets"][1]["serverIds"] == []
    assert v1["schemaVersion"] == 1
