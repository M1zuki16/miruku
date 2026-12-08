"""官号适配器：官方层白名单恰好两个 UID，非官号内容一律不进官方层。

第三方层（B 站资讯 UP、百科快照）由 `miruku/adapters/intel_sources.py` 负责，
它与这里的边界是：官方层只认白名单，第三方层不得出现白名单内的 UID。
"""

from __future__ import annotations

import importlib.util

import pytest

from miruku.adapters import official_intel as oi

OFFICIAL = {481648327, 552507635}


@pytest.fixture(autouse=True)
def _clear_cache():
    """每个用例前清缓存，避免上一条的搜索结果串进来。"""
    oi._CACHE.clear()
    yield
    oi._CACHE.clear()


def test_official_accounts_are_exactly_the_two_uids() -> None:
    """白名单就是国服 481648327 与日服 552507635，多一个都不行。"""
    assert set(oi.OFFICIAL_ACCOUNTS) == OFFICIAL
    assert oi.OFFICIAL_ACCOUNTS[481648327] == ("舞萌DX", "国服")
    assert oi.OFFICIAL_ACCOUNTS[552507635] == ("舞萌でらっくす公式", "日服")
    lines = oi.account_lines()
    assert len(lines) == 2
    assert {x["uid"] for x in lines} == OFFICIAL


def test_generic_search_adapters_are_gone() -> None:
    """通用搜索引擎模块与相关配置项已删除，不能悄悄回来。"""
    assert importlib.util.find_spec("miruku.adapters.websearch") is None
    from miruku.config import Settings

    s = Settings()
    for field in ("search_provider", "tavily_api_key", "exa_api_key", "serpapi_api_key"):
        assert not hasattr(s, field), f"配置项 {field} 应已删除"


def test_mock_only_returns_official_accounts() -> None:
    """mock 只返回官号内容，链接是 https。"""
    items = oi.search_official("新曲", limit=5, mock=True)
    assert items
    assert {x.uid for x in items} <= OFFICIAL
    assert all(x.url.startswith("https://") for x in items)


def test_space_results_filter_out_non_official(monkeypatch) -> None:
    """space 结果里的路人搬运要被过滤掉。"""
    def fake_space(uid: int, timeout: float):
        return [
            {"mid": uid, "title": "官号投稿A", "description": "新曲情报", "bvid": "BV1official",
             "created": 1791200000},
            {"mid": 99999999, "title": "路人搬运", "description": "非官号", "bvid": "BV1random",
             "created": 1791300000},   # 非官号，必须被丢弃
        ]

    monkeypatch.setattr(oi, "_space_videos", fake_space)
    monkeypatch.setattr(oi, "_dynamics", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("skip")))
    items = oi.search_official("新曲", limit=5)
    assert items, "应有结果"
    assert all(x.uid in OFFICIAL for x in items)
    assert all("路人搬运" not in x.title for x in items)
    assert any(x.title == "官号投稿A" for x in items)


def test_space_failure_falls_back_to_search_and_still_filters(monkeypatch) -> None:
    """space 报 412 时降级到搜索，结果仍只出官号，并标明来源是 search。"""
    from miruku.adapters.bilibili import BilibiliError

    def space_down(uid: int, timeout: float):
        raise BilibiliError("412")

    def fake_search(keyword: str, limit: int, timeout: float):
        return [
            {"mid": 552507635, "title": "公式の新曲", "description": "日服情报", "bvid": "BV1jp",
             "pubdate": 1791100000},
            {"mid": 55555555, "title": "第三方转载", "description": "", "bvid": "BV1no",
             "pubdate": 1791200000},
        ]

    monkeypatch.setattr(oi, "_space_videos", space_down)
    monkeypatch.setattr(oi, "_dynamics", space_down)
    monkeypatch.setattr(oi, "_search_by_keyword", fake_search)
    items = oi.search_official("新曲", limit=5)
    assert {x.uid for x in items} == {552507635}
    assert all("第三方转载" not in x.title for x in items)
    assert items[0].source == "search"


def test_all_sources_down_raises(monkeypatch) -> None:
    """所有来源都失败时抛错，不返回空结果冒充「没有新情报」。"""
    from miruku.adapters.bilibili import BilibiliError

    def down(*a, **k):
        raise BilibiliError("412")

    monkeypatch.setattr(oi, "_space_videos", down)
    monkeypatch.setattr(oi, "_dynamics", down)
    monkeypatch.setattr(oi, "_search_by_keyword", down)
    with pytest.raises(oi.OfficialIntelError):
        oi.search_official("新曲", limit=5)


def test_keyword_prefers_matches_but_falls_back_to_latest(monkeypatch) -> None:
    """关键词命中优先，全不命中才退回最新投稿。"""
    def fake_space(uid: int, timeout: float):
        return [
            {"mid": uid, "title": "无关投稿", "description": "", "bvid": "BV1a", "created": 1791400000},
            {"mid": uid, "title": "新曲追加情报", "description": "", "bvid": "BV1b", "created": 1791300000},
        ]

    monkeypatch.setattr(oi, "_space_videos", fake_space)
    monkeypatch.setattr(oi, "_dynamics", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("skip")))
    hit = oi.search_official("新曲", limit=5)
    assert any("新曲" in x.title for x in hit)
    # 关键词全不命中时仍返回最近内容（由工具层说明没找到相关）
    none = oi.search_official("完全不存在的关键词", limit=5)
    assert none


def test_tool_reports_tiered_sources(ctx=None) -> None:
    """工具返回两层：官方源状态齐全，第三方条目必须带 tier 与「未核实」口径。"""
    import sqlite3

    from miruku.agent.tools import ToolContext, build_tools
    from miruku.store import db

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    tools = build_tools(ToolContext(conn=conn, mock=True))
    out = tools["web_search"].handler(query="舞萌 新曲")
    assert out["ok"] is True
    assert {s["id"] for s in out["sources"]} >= {"bilibili_official", "official_site"}
    assert "官方层" in out["policy"] and "第三方层" in out["policy"]
    assert {r["tier"] for r in out["results"]} == {"official", "third_party"}
    assert {r["source"] for r in out["results"] if r["tier"] == "third_party"} <= {"B站 UP：示例资讯号"}
    assert {r["account"] for r in out["results"] if r["tier"] == "official"} <= {"舞萌DX", "舞萌でらっくす公式", ""}


def test_tool_failure_does_not_leak_or_fabricate(monkeypatch) -> None:
    """失败时不带 results，也不回传异常类名、接口名与状态码。"""
    import sqlite3

    from miruku.agent.tools import ToolContext, build_tools
    from miruku.store import db

    def down(self, query, limit=5):
        return {
            "hits": [],
            "sources": [
                {"id": "bilibili_official", "tier": "official", "name": "B站官号（国服/日服）",
                 "ok": False, "count": 0, "note": "不可用（网络或风控）"},
            ],
            "background": [],
        }

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    ctx = ToolContext(conn=conn)
    monkeypatch.setattr(ToolContext, "intel_search", down)
    out = build_tools(ctx)["web_search"].handler(query="本周更新")
    assert out["ok"] is False
    assert "results" not in out
    # 错误串只给用户可读的一句，不泄漏异常类名/内部接口名（官号主页 URL 里的 space.bilibili.com 属正常内容）
    err = out["error"]
    assert "OfficialIntelError" not in err and "BilibiliError" not in err and "412" not in err
    assert "没查到" in out["note"]
    # 逐源状态同样不能把异常类名带出去（模型会原样转述）
    assert all("Error" not in (s.get("note") or "") for s in out["sources"])
