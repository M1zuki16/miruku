"""水鱼 `df_*` 表落地：upsert 幂等、整表替换、快照元数据、脱敏与配额记录。

临时 SQLite，不碰 `data/miruku.db`，不联网。
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from miruku.store import divingfish as df

SONG_SD = {
    "id": 3,
    "title": "B.B.K.K.B.K.K.",
    "type": "SD",
    "ds": [4.0, 6.0, 10.0, 12.5, 13.7],
    "level": ["4", "6", "10", "12+", "13+"],
    "cids": [1, 2, 3, 4, 5],
    "charts": [{"notes": [10, 2, 1, 0, 3], "charter": "-"}],
    "basic_info": {"title": "B.B.K.K.B.K.K.", "artist": "nora2r", "genre": "舞萌", "bpm": 200,
                   "release_date": "", "from": "maimai", "is_new": False},
}
SONG_DX = {
    "id": 11466,
    "title": "群青シグナル",
    "type": "DX",
    "ds": [5.0, 8.2, 11.7, 13.9],
    "level": ["5", "8", "11+", "13+"],
    "cids": [7853, 7854, 7855, 7856],
    "charts": [],
    "basic_info": {"title": "群青シグナル", "artist": "テヅカ", "genre": "舞萌", "bpm": 206,
                   "from": "maimai でらっくす FESTiVAL", "is_new": True},
}
CHART_STATS = {
    "charts": {
        "3": [
            {"cnt": 5534.0, "diff": "5", "fit_diff": 5.02, "avg": 100.03, "avg_dx": 11041.3,
             "std_dev": 0.97, "dist": [1] * 14, "fc_dist": [1] * 5},
            {"cnt": 10.0, "diff": "7", "fit_diff": 6.96, "avg": 99.9, "avg_dx": 1.0,
             "std_dev": 1.4, "dist": [1] * 14, "fc_dist": [1] * 5},
        ]
    },
    "diff_data": {"5": {"achievements": 98.19, "dist": [0.02] * 14}},
}


@pytest.fixture()
def conn(tmp_path):
    c = sqlite3.connect(tmp_path / "t.db")
    c.row_factory = sqlite3.Row
    df.init_schema(c)
    yield c
    c.close()


def test_music_upsert_is_idempotent(conn):
    """同一批曲目写两次行数不变，字段按源刷新。"""
    assert df.upsert_music(conn, [SONG_SD, SONG_DX]) == 2
    assert df.upsert_music(conn, [SONG_SD, SONG_DX]) == 2
    assert df.counts(conn)["df_music"] == 2
    row = conn.execute("SELECT * FROM df_music WHERE song_id=3 AND type='SD'").fetchone()
    assert row["title"] == "B.B.K.K.B.K.K."
    assert json.loads(row["ds"]) == [4.0, 6.0, 10.0, 12.5, 13.7]
    assert row["version"] == "maimai"
    assert row["source_url"].endswith("/music_data")


def test_music_update_refreshes_fields(conn):
    """再次同步更新可变字段（bpm），不新增行。"""
    df.upsert_music(conn, [SONG_SD])
    changed = json.loads(json.dumps(SONG_SD))
    changed["basic_info"]["bpm"] = 210
    df.upsert_music(conn, [changed])
    assert conn.execute("SELECT bpm FROM df_music WHERE song_id=3").fetchone()[0] == 210
    assert df.counts(conn)["df_music"] == 1


def test_diff_music_reports_missing_and_extra(conn):
    """与源比对时缺失与多余分开报，key 精确到 song|type。"""
    df.upsert_music(conn, [SONG_DX, {"id": 999, "type": "DX", "title": "gone", "basic_info": {}}])
    diff = df.diff_music(conn, [SONG_SD, SONG_DX])
    assert diff["n_missing"] == 1 and diff["missing"] == ["3:SD"]
    assert diff["n_extra"] == 1 and diff["extra"] == ["999:DX"]


def test_chart_stats_upsert_and_idempotency(conn):
    """谱面统计与难度分布写两次不重复。"""
    charts, diffs = df.upsert_chart_stats(conn, CHART_STATS)
    assert (charts, diffs) == (2, 1)
    df.upsert_chart_stats(conn, CHART_STATS)
    counts = df.counts(conn)
    assert counts["df_chart_stat"] == 2 and counts["df_diff_data"] == 1
    row = conn.execute("SELECT * FROM df_chart_stat WHERE song_id=3 AND seq=0").fetchone()
    assert row["level_label"] == "5" and row["cnt"] == 5534


def test_ranking_replaces_whole_table(conn):
    """榜单整表替换：新数据覆盖旧榜，不累加。"""
    assert df.replace_ranking(conn, [{"username": "a", "ra": 1}, {"username": "b", "ra": 2}]) == 2
    assert df.replace_ranking(conn, [{"username": "c", "ra": 3}]) == 1
    assert df.counts(conn)["df_rating_ranking"] == 1
    assert conn.execute("SELECT username FROM df_rating_ranking").fetchone()[0] == "c"


def test_snapshot_meta_keeps_weak_etag_verbatim(conn):
    """ETag 原样保存（连引号一起），剥掉引号下次就拿不到 304。"""
    etag = 'W/"69a97292b6e82d7bd88f7e385dde5517"'
    df.set_snapshot_meta(conn, "music", etag=etag, payload=[SONG_SD], row_count=1)
    meta = df.get_snapshot_meta(conn, "music")
    assert meta["etag"] == etag                      # 原样保存，剥引号就拿不到 304
    assert meta["row_count"] == 1 and len(meta["sha256"]) == 64
    df.set_snapshot_meta(conn, "music", etag=etag, payload=[SONG_SD], row_count=1)
    assert df.get_snapshot_meta(conn, "music")["sha256"] == meta["sha256"]   # 内容哈希稳定


def test_player_snapshot_is_append_only(conn):
    """成绩快照只追加不覆盖，历史可比。"""
    payload = {"rating": 15000, "records": [{"song_id": 3, "achievements": 100.5}]}
    t1 = df.add_player_snapshot(conn, "me", payload, filters={"level_index": 3}, fetched_at="2026-12-04T00:00:00+08:00")
    t2 = df.add_player_snapshot(conn, "me", payload, fetched_at="2026-12-05T00:00:00+08:00")
    assert (t1, t2) != ("", "")
    assert df.counts(conn)["df_player_snapshot"] == 2
    row = conn.execute("SELECT * FROM df_player_snapshot WHERE fetched_at=?", (t1,)).fetchone()
    assert json.loads(row["filters"]) == {"level_index": 3}
    assert row["record_count"] == 1


def test_player_masks_qq(conn):
    """玩家行只存脱敏 QQ：raw 里也不许出现明文，过短的号全掩码。"""
    df.upsert_player(conn, "me", {"nickname": "n", "rating": 15000, "bind_qq": "13800138000", "mask": True})
    row = conn.execute("SELECT * FROM df_player").fetchone()
    assert row["bind_qq_masked"] == "13****00"
    assert row["mask"] == 1
    assert "13800138000" not in row["raw"]      # 明文 QQ 不进 raw
    assert df.mask_qq("12") == "****" and df.mask_qq("") == ""


def test_token_table_stores_no_plaintext(conn):
    """token 表只有指纹与元数据，没有 access/refresh 明文列。"""
    df.log_token(conn, "sub:1", token_fp="abc123", scope="prober.records.read", expires_at=1.0, mode="public")
    row = dict(conn.execute("SELECT * FROM df_token").fetchone())
    assert set(row) == {"subject", "token_fp", "scope", "expires_at", "mode", "updated_at"}
    assert "access_token" not in row and "refresh_token" not in row


def test_quota_log_accumulates(conn):
    """配额按端点累计当日次数。"""
    df.log_quota(conn, "/player/records")
    df.log_quota(conn, "/player/records")
    df.log_quota(conn, "/query/player")
    today = df.quota_today(conn)
    assert today["/player/records"] == 2 and today["/query/player"] == 1
