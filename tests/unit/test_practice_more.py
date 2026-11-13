"""多轮「再推荐几首」：会话账本去重、批次计数、档位推完、切服重置。

账本按会话与地区隔离；推完的档位要说「已推荐完」，不能把旧曲再端一遍。
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator

import pytest

from miruku.agent.tools import ToolContext, build_tools
from miruku.domain.practice import (
    Candidate,
    RecommendationLedger,
    normalize_title,
    rank_tier,
    tier_candidates,
)
from miruku.store import db
from miruku.store import divingfish as df


def _mini_conn(levels: list[float]) -> sqlite3.Connection:
    """内存库只建 schema，再塞给定定数的 MASTER 谱面；没有 avg 时按拟合定数分档。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    df.init_schema(conn)
    for i, level in enumerate(levels):
        conn.execute("INSERT INTO songs (id, title) VALUES (?, ?)", (f"dsng_{i}", f"练习曲{i}"))
        conn.execute(
            "INSERT INTO sheets (id, song_id, type, difficulty, level, jp_baseline_level,"
            " server_ids, is_special) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (f"dsht_{i}", f"dsng_{i}", "dx", "master", f"{level:.1f}", level, "jp;intl;usa;cn"),
        )
    conn.commit()
    return conn


#: 每档 4 首：第一批 3 首、第二批 1 首、第三批推完
LEVELS = [13.4] * 4 + [13.7] * 4 + [14.1] * 4


@pytest.fixture()
def conn() -> Iterator[sqlite3.Connection]:
    c = _mini_conn(LEVELS)
    yield c
    c.close()


def _tool(ctx: ToolContext):
    """取带账本的 practice_catalog 工具。"""
    return build_tools(ctx)["practice_catalog"]


def _titles(out: dict) -> list[str]:
    """把三档候选拍平成曲名列表。"""
    return [item["title"] for songs in out["songs"].values() for item in songs]


def _ask(tool, **kwargs) -> dict:
    """以 14000→15000 调一次工具，额外参数可覆盖。"""
    return tool.handler(current_rating=14000, target_rating=15000, **kwargs)


def _add_waterfish(conn: sqlite3.Connection, levels: list[float], avgs: list[float]) -> None:
    """给 mini 库灌水鱼 chart_stats：曲名 → 拟合定数与全服达成率。

    `_db_key` 用 `df_snapshot_meta.fetched_at` 区分索引缓存，这里写独立时间戳，
    避免与其他内存库共用同一份空索引。
    """
    for i, (level, avg) in enumerate(zip(levels, avgs, strict=True)):
        conn.execute(
            "INSERT INTO df_music (song_id, type, title) VALUES (?, 'DX', ?)",
            (1000 + i, f"练习曲{i}"),
        )
        conn.execute(
            "INSERT INTO df_chart_stat (song_id, seq, level_label, cnt, fit_diff, avg)"
            " VALUES (?, 3, ?, 30000, ?, ?)",
            (1000 + i, f"{level:.1f}", level, avg),
        )
    conn.execute(
        "INSERT INTO df_snapshot_meta (key, fetched_at) VALUES ('music', '2026-12-07T00:00:00Z')"
    )
    conn.commit()


# --------------------------------------------------------------- 纯函数：账本与排除


def test_normalize_title_ignores_case_and_spaces() -> None:
    """曲名归一化忽略大小写与首尾空格；空输入给空串。"""
    assert normalize_title("  Lover's  Trick ") == normalize_title("lover's trick")
    assert normalize_title("") == ""
    assert normalize_title(None) == ""  # type: ignore[arg-type]


def test_ledger_remember_snapshot_restore() -> None:
    """账本记已推曲目与批次号，快照可回滚。"""
    ledger = RecommendationLedger()
    assert ledger.seen() == set() and ledger.batches == 0

    ledger.remember(["A", "a", " B "])
    assert ledger.seen() == {"a", "b"}          # 同一首只记一次（归一化后）
    assert ledger.batches == 1 and len(ledger) == 2

    snap = ledger.snapshot()
    ledger.remember(["C"])
    assert ledger.batches == 2 and len(ledger) == 3

    ledger.restore(snap)                        # 一轮失败 → 回滚
    assert ledger.batches == 1 and ledger.seen() == {"a", "b"}

    ledger.reset()
    assert ledger.seen() == set() and ledger.batches == 0


def _c(title: str, level: float) -> Candidate:
    """造一个 DX / MASTER 候选。"""
    return Candidate(title=title, type="DX", difficulty="MASTER",
                     level_text=str(level), internal_level=level, fit_level=level)


def test_rank_tier_excludes_titles_case_insensitively() -> None:
    """排除集按归一化曲名比对，大小写不影响。"""
    pool = [_c("A", 13.4), _c("B", 13.4), _c("C", 13.4)]
    assert [c.title for c, _ in rank_tier(pool, "稳分区", 13.4, 13.9)] == ["A", "B", "C"]
    assert [c.title for c, _ in rank_tier(
        pool, "稳分区", 13.4, 13.9, exclude={normalize_title("a")}
    )] == ["B", "C"]


def test_tier_candidates_matches_classification() -> None:
    """分档函数只返回该档候选。"""
    pool = [_c("稳", 13.4), _c("练", 13.7), _c("挑", 14.1)]
    assert [c.title for c in tier_candidates(pool, "稳分区", 13.4, 13.9)] == ["稳"]
    assert [c.title for c in tier_candidates(pool, "主练区", 13.4, 13.9)] == ["练"]
    assert [c.title for c in tier_candidates(pool, "挑战区", 13.4, 13.9)] == ["挑"]


# --------------------------------------------------------------- 工具：分页与推完


def test_first_batch_is_unchanged_and_marked_as_batch_one(conn) -> None:
    """首批不标批次、不跳已见，三档各 3 首。"""
    out = _ask(_tool(ToolContext(conn=conn)))
    assert out["batch"] == 1 and out["skipped_seen"] == 0
    assert out["tiers_exhausted"] == []
    assert all(len(songs) == 3 for songs in out["songs"].values())
    assert "本批为第" not in out["plan_text"]        # 首批不加噪音
    assert out["tier_remaining"] == {"稳分区": 1, "主练区": 1, "挑战区": 1}


def test_second_batch_never_repeats_the_first(conn) -> None:
    """第二批与第一批零交集，并报出跳过的条数。"""
    ledger = RecommendationLedger()
    tool = _tool(ToolContext(conn=conn, practice_ledger=ledger))

    first = _ask(tool)
    second = _ask(tool)

    a, b = _titles(first), _titles(second)
    assert a and b
    assert set(a).isdisjoint(b), "第二批又推了第一批的曲目"
    assert second["batch"] == 2 and second["skipped_seen"] == len(a)
    assert "第 2 批" in second["plan_text"]
    # 每档还剩 1 首（4 首 − 已推 3 首）
    assert second["tier_remaining"] == {"稳分区": 0, "主练区": 0, "挑战区": 0}
    assert second["tiers_exhausted"] == []


def test_batch_three_reports_tiers_exhausted(conn) -> None:
    """第三批推完剩余曲目并声明各档已推完；第四批返回空且批次号不再增长。"""
    ledger = RecommendationLedger()
    tool = _tool(ToolContext(conn=conn, practice_ledger=ledger))

    first, second = _ask(tool), _ask(tool)
    third = _ask(tool)

    assert set(_titles(first)) | set(_titles(second)) | set(_titles(third)) == {
        f"练习曲{i}" for i in range(len(LEVELS))
    }
    assert _titles(third) == []
    assert third["batch"] == 3
    assert third["tiers_exhausted"] == ["稳分区", "主练区", "挑战区"]
    assert third["tier_remaining"] == {"稳分区": 0, "主练区": 0, "挑战区": 0}
    assert "已推荐完" in third["plan_text"]
    assert "全部推荐完" in third["plan_text"]
    assert "本会话该档已推荐完（共 4 首）" in third["plan_text"]

    fourth = _ask(tool)                     # 推完之后再问：仍不编曲目、不再涨批次
    assert _titles(fourth) == [] and fourth["batch"] == 3


def test_exclude_titles_is_honored_without_ledger(conn) -> None:
    """显式排除的曲目不出现，正文说明按用户要求跳过。"""
    tool = _tool(ToolContext(conn=conn))
    base = _ask(tool)
    drop = base["songs"]["稳分区"][0]["title"]

    out = _ask(tool, exclude_titles=[drop])
    assert drop not in _titles(out)
    assert out["excluded_titles"] == [drop]
    assert f"按你的要求跳过：《{drop}》" in out["plan_text"]


def test_fresh_restarts_from_the_first_batch(conn) -> None:
    """fresh=true 从第一批重来，结果与首次一致。"""
    tool = _tool(ToolContext(conn=conn, practice_ledger=RecommendationLedger()))

    first = _ask(tool)
    _ask(tool)
    restarted = _ask(tool, fresh=True)

    assert restarted["batch"] == 1 and restarted["skipped_seen"] == 0
    assert _titles(restarted) == _titles(first)


def test_without_ledger_output_stays_deterministic(conn) -> None:
    """没有账本时（CLI、评测、直接调 handler）同一入参恒定输出。"""
    tool = _tool(ToolContext(conn=conn))
    assert _titles(_ask(tool)) == _titles(_ask(tool))


def test_focus_pool_exhaustion_does_not_fall_back_to_seen_songs(conn) -> None:
    """带标签时该档推完可以全库补位，但绝不补已推过的。"""
    conn.execute("INSERT INTO tags (id, name) VALUES ('t1', '交互')")
    for i in range(4):
        conn.execute("INSERT INTO tag_sheets VALUES (?, ?, 'dx', 'master', 't1')",
                     (f"dsng_{i}", f"dsht_{i}"))
    conn.commit()

    tool = _tool(ToolContext(conn=conn, practice_ledger=RecommendationLedger()))
    first = tool.handler(current_rating=14000, target_rating=15000, focus="交互")
    second = tool.handler(current_rating=14000, target_rating=15000, focus="交互")
    assert "交互" in first["focus_used"]
    assert set(_titles(first)).isdisjoint(_titles(second))


def test_ledger_region_isolation(conn) -> None:
    """切服要重开账本：别服的已推记录不能挡住本服候选。"""
    ledger = RecommendationLedger()
    cn_tool = _tool(ToolContext(conn=conn, region_server="cn", practice_ledger=ledger))
    _ask(cn_tool)
    second_cn = _ask(cn_tool)
    assert second_cn["batch"] == 2 and ledger.region == "cn"

    jp_tool = _tool(ToolContext(conn=conn, region_server="jp", practice_ledger=ledger))
    first_jp = _ask(jp_tool)
    assert first_jp["batch"] == 1
    assert first_jp["skipped_seen"] == 0, "切到日服后仍带着国服的已推记录"
    assert ledger.region == "jp"

    # 切回国服同样重开，不沿用日服的记录
    back_cn = _ask(_tool(ToolContext(conn=conn, region_server="cn", practice_ledger=ledger)))
    assert back_cn["batch"] == 1 and back_cn["skipped_seen"] == 0


def test_ledger_region_change_keeps_snapshot_consistent(conn) -> None:
    """切服后账本清空、批次归零，地区随之更新。"""
    ledger = RecommendationLedger()
    ledger.use_region("cn")
    ledger.remember(["A"])
    snap = ledger.snapshot()
    ledger.use_region("jp")                 # 切服即清空：别服的已推记录不能挡住本服候选
    assert ledger.seen() == set() and ledger.batches == 0
    ledger.restore(snap)                    # 失败回滚要连 region 一起复原
    assert ledger.region == "cn" and ledger.seen() == {"a"} and ledger.batches == 1


def test_tier_exhaustion_with_server_avg_matches_reported_case() -> None:
    """用户原始场景：稳分区只有 3 首时，第二批说「已推荐完」，主练与挑战继续往下取。"""
    levels = [13.4] * 3 + [13.7] * 4 + [14.1] * 4
    avgs = [100.5] * 3 + [99.5] * 4 + [98.5] * 4
    conn = _mini_conn(levels)
    try:
        _add_waterfish(conn, levels, avgs)
        tool = _tool(ToolContext(conn=conn, practice_ledger=RecommendationLedger()))

        first = _ask(tool)
        second = _ask(tool)

        assert first["avg_available"] is True
        assert [len(first["songs"][t]) for t in ("稳分区", "主练区", "挑战区")] == [3, 3, 3]
        assert set(_titles(first)).isdisjoint(_titles(second))
        assert second["songs"]["稳分区"] == []
        assert second["tiers_exhausted"] == ["稳分区"]
        assert "已推荐完（共 3 首）" in second["plan_text"]
        assert second["songs"]["主练区"] and second["songs"]["挑战区"]
    finally:
        conn.close()


# --------------------------------------------------------------- 服务层：会话隔离与回滚


class _ToolOnceBackend:
    """每轮先要一次 practice_catalog，拿到工具结果后再收尾。"""

    name = "practice-once"

    def __init__(self) -> None:
        self.results: list[dict] = []

    def complete(self, messages, tools):
        last = messages[-1]
        if last.get("role") == "tool":
            self.results.append(json.loads(last["content"]))
            return {"content": "ok", "tool_calls": []}
        return {"content": "", "tool_calls": [{
            "id": "call-1", "name": "practice_catalog",
            "arguments": {"current_rating": 14000, "target_rating": 15000},
        }]}


class _BoomAfterToolBackend:
    """第一轮的工具调用照常执行，随后上游报错（模拟中途断流）。"""

    name = "boom-after-tool"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if self.calls == 1:
            return {"content": "", "tool_calls": [{
                "id": "call-1", "name": "practice_catalog",
                "arguments": {"current_rating": 14000, "target_rating": 15000},
            }]}
        raise RuntimeError("upstream down")


def _service(conn: sqlite3.Connection, backend):
    """造一个 ChatService，后端用给定替身。"""
    from miruku.app import AppContext
    from miruku.config import Settings
    from miruku.service import ChatService

    tool_ctx = ToolContext(conn=conn)
    settings = Settings(_env_file=None)
    app_ctx = AppContext(
        settings=settings,
        conn=conn,
        kb=None,  # type: ignore[arg-type]
        tools=build_tools(tool_ctx),
        system_prompt="test",
        tool_ctx=tool_ctx,
    )
    return ChatService(settings=settings, ctx=app_ctx,
                       backend_factory=lambda _settings: backend)


def test_chat_service_keeps_ledger_per_session(conn) -> None:
    """会话各自一份账本：同会话续推，新会话从头开始。"""
    backend = _ToolOnceBackend()
    svc = _service(conn, backend)

    svc.ask("我 14000 想上 15000", "s1")
    svc.ask("这些我都达成了，请帮我再推荐几首", "s1")
    svc.ask("我也是 14000", "s2")            # 另一个会话：从第一批开始

    first, second, other = backend.results
    assert first["batch"] == 1 and second["batch"] == 2 and other["batch"] == 1
    assert set(_titles(first)).isdisjoint(_titles(second))
    assert _titles(other) == _titles(first)


def test_failed_turn_rolls_back_ledger(conn) -> None:
    """中途失败要回滚账本，下一轮仍能拿到完整第一批。"""
    boom = _BoomAfterToolBackend()
    svc = _service(conn, boom)
    with pytest.raises(RuntimeError):
        svc.ask("我 14000 想上 15000", "s1")
    assert len(svc._session("s1").practice_ledger) == 0

    good = _ToolOnceBackend()
    svc._backend_factory = lambda _settings: good
    svc.ask("我 14000 想上 15000", "s1")
    assert good.results[0]["batch"] == 1
    assert len(good.results[0]["songs"]["稳分区"]) == 3


def test_failed_stream_rolls_back_ledger(conn) -> None:
    """流式失败同样回滚，账本不留半批。"""
    boom = _BoomAfterToolBackend()
    svc = _service(conn, boom)
    with pytest.raises(RuntimeError):
        list(svc.stream("我 14000 想上 15000", "s1"))
    assert len(svc._session("s1").practice_ledger) == 0
