"""水鱼定数优先层（`df_merge`）：优先级、冲突标记、歧义、冲突统计与工具接线。

优先级：水鱼 > KB 国服覆盖 > 日服基线；水鱼缺该难度时回落 KB。
"""

from __future__ import annotations

import sqlite3
from types import SimpleNamespace

import pytest

from miruku.store import df_merge
from miruku.store.divingfish import SCHEMA as DF_SCHEMA
from miruku.store.repo import Sheet

KB_SCHEMA = """
CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL, artist TEXT, category TEXT, bpm REAL,
                    debut_version TEXT, is_new INTEGER, is_locked INTEGER, reading TEXT);
CREATE TABLE sheets (id TEXT PRIMARY KEY, song_id TEXT NOT NULL, type TEXT NOT NULL, difficulty TEXT NOT NULL,
                     level TEXT, jp_baseline_level REAL, note_count INTEGER, note_designer TEXT, version TEXT,
                     release_date TEXT, server_ids TEXT, is_special INTEGER DEFAULT 0, internal_id INTEGER);
CREATE TABLE sheet_server_override (sheet_id TEXT NOT NULL, server TEXT NOT NULL, level TEXT,
                                    internal_level REAL, version TEXT, source TEXT, fetched_at TEXT,
                                    PRIMARY KEY (sheet_id, server));
CREATE TABLE aliases (song_id TEXT NOT NULL, name TEXT NOT NULL);
"""


def _sheet(conn, sid, song_id, stype, diff, level, internal, special=0):
    """直接写库造一张谱面，跳过完整装载流程。"""
    conn.execute(
        "INSERT INTO sheets (id, song_id, type, difficulty, level, jp_baseline_level, note_count, note_designer,"
        " version, release_date, server_ids, is_special) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, song_id, stype, diff, level, internal, 500, "-", "maimai", "2020-01-01", "jp;cn", special),
    )


@pytest.fixture()
def conn(tmp_path):
    df_merge._CACHE.clear()
    c = sqlite3.connect(tmp_path / "t.db")
    c.row_factory = sqlite3.Row
    c.executescript(KB_SCHEMA)
    c.executescript(DF_SCHEMA)
    c.execute("INSERT INTO songs (id, title, artist, debut_version) VALUES ('dsng_a','Song A','artist','maimai')")
    c.execute("INSERT INTO songs (id, title, artist, debut_version) VALUES ('dsng_b','Song B','artist','maimai')")
    for sid, diff, level, lv in [
        ("a_basic", "basic", "3", 3.0),
        ("a_adv", "advanced", "6", 6.0),
        ("a_exp", "expert", "9", 9.0),
        ("a_mas", "master", "12", 12.0),
        ("a_rem", "remaster", "13", 13.0),
    ]:
        _sheet(c, sid, "dsng_a", "dx", diff, level, lv)
    _sheet(c, "b_exp", "dsng_b", "std", "expert", "10+", 10.7)
    _sheet(c, "a_special", "dsng_a", "dx", "【宴】", "?", 14.0, special=1)
    # 国服覆盖：advanced 6.0 → 5.5
    c.execute("INSERT INTO sheet_server_override (sheet_id, server, internal_level, source) VALUES ('a_adv','cn',5.5,'dxdata')")
    # 水鱼：Song A 只有 4 个难度；expert/master 与 KB 国服值不同
    c.execute(
        "INSERT INTO df_music (song_id, type, title, ds, levels, source_url, fetched_at)"
        " VALUES (101,'DX','Song A','[3.0,6.0,9.5,12.5]','[\"3\",\"6\",\"9+\",\"12+\"]','u','2026-12-04T00:00:00')"
    )
    c.execute(
        "INSERT INTO df_music (song_id, type, title, ds, levels, source_url, fetched_at)"
        " VALUES (202,'SD','Song B','[4.0,7.0,10.7,13.5,14.0]','[\"4\",\"7\",\"10+\",\"13+\",\"14\"]','u','2026-12-04T00:00:00')"
    )
    c.execute("INSERT INTO df_snapshot_meta (key, fetched_at) VALUES ('music','2026-12-04T00:00:00')")
    c.commit()
    yield c
    c.close()
    df_merge._CACHE.clear()


def test_df_wins_and_conflict_is_flagged(conn):
    """水鱼与 KB 不同时以水鱼为准，同时保留 KB 值并标冲突与差值。"""
    res = df_merge.resolve(conn, "Song A", "dx", "advanced")
    assert res is not None
    assert res.source == df_merge.SOURCE_DF
    assert res.internal_level == 6.0
    assert res.kb_cn_internal_level == 5.5          # KB 国服覆盖保留可回查
    assert res.conflict is True
    assert res.delta == pytest.approx(0.5)
    d = res.as_dict
    assert d["level_source"] == df_merge.SOURCE_DF and "level_conflict" in d


def test_df_value_equal_to_kb_is_not_conflict(conn):
    """两边值相同时不算冲突，source 仍记水鱼（它是有数据的那层）。"""
    res = df_merge.resolve(conn, "Song B", "std", "expert")
    assert res.internal_level == 10.7 and res.conflict is False
    assert res.source == df_merge.SOURCE_DF


def test_fallback_when_df_has_fewer_difficulties(conn):
    """水鱼缺该难度时回落 KB 基线，并标明这是日服基线。"""
    res = df_merge.resolve(conn, "Song A", "dx", "remaster")
    assert res.internal_level == 13.0
    assert res.source == df_merge.SOURCE_KB_JP
    assert res.kb_internal_level == 13.0


def test_special_difficulty_is_ignored(conn):
    """宴谱不进主解析：它没有可比的定数。"""
    assert df_merge.resolve(conn, "Song A", "dx", "【宴】") is None


def test_ambiguous_join_is_flagged(conn):
    # 同名同类型再来一首 → 匹配不唯一，此时**不套用水鱼值**（否则会改错另一首）
    """同名多曲连到 KB 时标 ambiguous 并取第一条；不能静默挑一条装确定。"""
    conn.execute("INSERT INTO songs (id, title, artist) VALUES ('dsng_dup','Song A','x')")
    _sheet(conn, "dup_mas", "dsng_dup", "dx", "master", "12", 12.3)
    conn.commit()
    df_merge._CACHE.clear()
    res = df_merge.resolve(conn, "Song A", "dx", "master")
    assert res.ambiguous is True
    assert res.internal_level == 12.0               # 第一条 KB 记录（不是水鱼 12.5）
    assert "level_join_ambiguous" in res.as_dict


def test_report_counts(conn):
    """冲突统计按难度列出，与「对日服基线的差值」分开计数。"""
    rep = df_merge.report(conn)
    assert rep["df_preferred_sheets"] == 5          # Song A 的 4 张 + Song B 1 张
    assert rep["conflict_count"] == 3               # advanced / expert / master 与 KB 国服值不同
    assert {c["difficulty"] for c in rep["conflicts"]} == {"advanced", "expert", "master"}
    assert rep["vs_jp_baseline_diff"] == 2          # advanced 水鱼=日服基线 6.0，只有 expert/master 不同
    assert rep["by_source"][df_merge.SOURCE_DF] == 5
    assert rep["by_source"][df_merge.SOURCE_KB_JP] == 1
    assert "水鱼" in rep["policy"]


def test_index_is_cached_until_snapshot_changes(conn):
    """索引按快照哈希缓存：快照没变就复用，变了必须重建。"""
    first = df_merge.get_index(conn)
    assert df_merge.get_index(conn) is first
    conn.execute("UPDATE df_snapshot_meta SET fetched_at='2026-12-05T00:00:00' WHERE key='music'")
    conn.commit()
    assert df_merge.get_index(conn) is not first


def test_server_specific_resolution(conn):
    """分服解析互不串味：cn 走水鱼，jp/intl 各用自己 KB 覆盖或基线。"""
    cn = df_merge.resolve(conn, "Song A", "dx", "expert", "cn")
    jp = df_merge.resolve(conn, "Song A", "dx", "expert", "jp")
    intl = df_merge.resolve(conn, "Song A", "dx", "expert", "intl")
    assert cn.internal_level == 9.5 and cn.source == df_merge.SOURCE_DF
    assert jp.internal_level == 9.0 and jp.source == df_merge.SOURCE_KB_JP
    assert intl.internal_level == 9.0 and intl.source == df_merge.SOURCE_KB_JP
    assert cn.levels_by_server == {"cn": 9.5, "intl": 9.0, "jp": 9.0}
    assert cn.server == "cn" and jp.server == "jp"


def test_level_lookup_bucket_is_per_server(conn):
    """定数反查按服分桶：日服 9.0 的谱面不能出现在 9.5 档。"""
    cn_95 = [s.id for s, _ in df_merge.members_at_level(conn, 9.5, server="cn")]
    jp_95 = [s.id for s, _ in df_merge.members_at_level(conn, 9.5, server="jp")]
    jp_90 = [s.id for s, _ in df_merge.members_at_level(conn, 9.0, server="jp")]
    assert "a_exp" in cn_95            # 国服：水鱼 9.5
    assert "a_exp" not in jp_95        # 日服：基线 9.0，不在 9.5 档
    assert "a_exp" in jp_90


def test_members_at_level_moves_charts_between_buckets(conn):
    """被水鱼改档的谱面要移出新档，反查结果不能新旧各留一份。"""
    at_95 = [(s.title, s.difficulty) for s, _ in df_merge.members_at_level(conn, 9.5)]
    assert ("Song A", "expert") in at_95                 # KB 记 9.0，水鱼记 9.5 → 归到 9.5
    at_90 = [(s.title, s.difficulty) for s, _ in df_merge.members_at_level(conn, 9.0)]
    assert ("Song A", "expert") not in at_90             # 已改档，9.0 里不应再出现
    at_107 = [(s.title, s.difficulty) for s, _ in df_merge.members_at_level(conn, 10.7)]
    assert ("Song B", "expert") in at_107                # 两边一致，正常命中
    assert df_merge.members_at_level(conn, 99.9) == []


def test_special_sheets_only_with_include_special(conn):
    """宴谱默认不进主索引，只有显式 include_special 才补进来。"""
    assert [s.id for s, _ in df_merge.members_at_level(conn, 14.0)] == []
    got = [(s.id, s.difficulty) for s, _ in df_merge.members_at_level(conn, 14.0, include_special=True)]
    assert got == [("a_special", "【宴】")]


def test_sheet_ids_in_range_and_resolve(conn):
    """区间查询与单张解析走同一优先级；查不到返回 None，不猜一个值。"""
    in_95 = df_merge.sheet_ids_in_range(conn, 9.5, 9.5)
    assert in_95 == ["a_exp"]                     # 水鱼把 expert 定在 9.5
    assert "a_exp" not in df_merge.sheet_ids_in_range(conn, 9.0, 9.4)
    assert df_merge.resolved_level_of(conn, "a_exp").internal_level == 9.5
    assert df_merge.resolved_level_of(conn, "nope") is None


def test_range_returns_none_without_df(conn):
    """没有水鱼数据时返回 None，由调用方回落 KB SQL；空列表会被当成「没有谱面」。"""
    conn.execute("DELETE FROM df_music")
    conn.commit()
    df_merge._CACHE.clear()
    assert df_merge.sheet_ids_in_range(conn, 9.0, 9.5) is None   # 调用方回落 KB SQL


def test_practice_tier_uses_resolved_level_without_stats(conn):
    """没有全服数据时按解析后的定数分档；水鱼改档会改变档位归属。"""
    from miruku.agent.tools import _practice_pool
    from miruku.domain.practice import Candidate, classify_tier

    ctx = SimpleNamespace(conn=conn, region_server="cn")
    rows, _fb = _practice_pool(ctx, 6.0, 12.0, "", (), server="cn")
    row = next(r for r in rows if r["id"] == "a_exp")
    res = df_merge.resolved_level_of(conn, row["id"], "cn")
    assert res is not None and res.internal_level == 9.5          # 水鱼值，不是 KB 的 9.0
    cand = Candidate(
        title=row["title"], type=row["type"], difficulty=row["difficulty"],
        level_text=row["level"], internal_level=float(res.internal_level),
    )
    # 没有拟合/全服数据时用「解析后的标称定数」对照达标所需评级
    assert classify_tier(cand, 9.6, 9.9) == "稳分区"               # 9.5 ≤ SSS+ 所需 9.6
    assert classify_tier(cand, 9.4, 9.6) == "主练区"               # 9.4 < 9.5 ≤ SSS 所需 9.6
    assert classify_tier(cand, 9.0, 9.4) == "挑战区"               # 高于 SSS+ 与 SSS 所需


def test_text_distribution_uses_df_levels(conn):
    # expert：Song A 水鱼 9.5 → "9+"（KB 记 "9"）；Song B 两边一致 → "10+"
    """等级分布按解析后定数统计，未知难度返回空字典。"""
    assert df_merge.text_distribution(conn, "expert") == {"9+": 1, "10+": 1}
    assert df_merge.text_distribution(conn, "remaster") == {"13": 1}
    assert df_merge.text_distribution(conn, "nonexistent") == {}


def test_delta_vs_baseline_treats_null_as_zero():
    """差值计算把 NULL 当 0，不能 `int - None` 抛异常。"""
    from miruku.agent.tools.lookup import _delta_vs_baseline

    assert _delta_vs_baseline({"12+": 1, "13": None}, {"12+": 1, "13": 2}) == {"13": -2}
    assert _delta_vs_baseline({"12+": 2}, {}) == {"12+": 2}
    assert _delta_vs_baseline({}, {"12": None}) == {}


def test_level_lookup_and_sheet_stats_wired(conn):
    """工具层带出定数来源策略，以及相对 KB 的分布差值。"""
    from miruku.agent.tools import _level_lookup, _sheet_stats

    ctx = SimpleNamespace(conn=conn, region_server="cn")
    out = _level_lookup(ctx, 9.5)
    assert out["count"] == len(out["rows"]) == 1
    assert out["rows"][0]["level_source"] == df_merge.SOURCE_DF
    assert "水鱼" in out["level_source_policy"]

    stats = _sheet_stats(ctx, "紫谱")
    assert stats["count"] == stats["sum_of_levels"]
    assert stats["level_distribution"] == [{"level": "12+", "count": 1}]
    assert stats["level_distribution_delta_vs_kb"] == {"12": -1, "12+": 1}


def test_tool_layer_merges_level_and_source(conn):
    """工具返回把 internal_level 换成水鱼值，同时保留 KB 值可回查。"""
    from miruku.agent.tools import _sheet_dict_df

    sheet = Sheet(
        id="a_adv", song_id="dsng_a", title="Song A", type="dx", difficulty="advanced",
        level="6", internal_level=6.0, note_count=500, version="maimai",
        release_date="2020-01-01", server_ids=("jp", "cn"),
    )
    item = _sheet_dict_df(SimpleNamespace(conn=conn), "Song A", sheet)
    assert item["internal_level"] == 6.0
    assert item["level_source"] == df_merge.SOURCE_DF
    assert item["kb_cn_internal_level"] == 5.5
    assert "level_conflict" in item
