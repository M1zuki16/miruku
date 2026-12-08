"""情报源分层：官方层与第三方层各自降级、第三方必须标注、两层不互相冒充。

全部用假数据，不联网：官方站与 B 站搜索都在测试里替换掉。
"""

from __future__ import annotations

import sqlite3

import pytest

from miruku.adapters import intel_sources as isrc
from miruku.adapters.official_intel import IntelItem, OfficialIntelError
from miruku.agent.tools import ToolContext, build_tools
from miruku.store import db

#: 官方站夹具：一条含「新曲」，一条只有无关公告
SITE_ROWS = [
    {"date": "2026年12月4日", "title": "12/4(金)「デコミクちほー」オープン！新曲追加",
     "desc": "新曲追加のお知らせ", "permalink": "https://info-maimai.sega.jp/9689/"},
    {"date": "2026年12月2日", "title": "設置店舗情報のメンテナンスについて",
     "desc": "メンテナンス", "permalink": "https://info-maimai.sega.jp/9600/"},
]

COMMUNITY_ROWS = [
    {"mid": 552507635, "author": "舞萌でらっくす公式", "title": "官号新曲情报",
     "description": "官号自己发的", "bvid": "BV1official", "pubdate": 1796100000},
    {"mid": 100000002, "author": "资讯搬运工", "title": "【舞萌DX】本周版本更新速报",
     "description": "整理官方信息", "bvid": "BV1third", "pubdate": 1796200000},
    {"mid": 100000003, "author": "手元主播", "title": "【舞萌DX】某曲 MASTER AP 手元",
     "description": "纯手元记录", "bvid": "BV1hand", "pubdate": 1796300000},
    # 简介里的「每日更新」是 UP 主固定话术，不能当准入条件
    {"mid": 100000004, "author": "日更UP", "title": "【舞萌DX】少女A AP",
     "description": "每日更新，欢迎关注", "bvid": "BV1daily", "pubdate": 1796400000},
]


@pytest.fixture(autouse=True)
def _clear_caches():
    """每个用例前清缓存：否则上一条的官方站结果会串进下一条。"""
    isrc._SITE_CACHE.clear()
    isrc._COMMUNITY_CACHE.clear()
    yield
    isrc._SITE_CACHE.clear()
    isrc._COMMUNITY_CACHE.clear()


@pytest.fixture()
def site(monkeypatch):
    """官方站固定返回 SITE_ROWS。"""
    monkeypatch.setattr(isrc, "_fetch_official_site", lambda timeout: list(SITE_ROWS))
    return SITE_ROWS


@pytest.fixture()
def community(monkeypatch):
    """B 站搜索固定返回 COMMUNITY_ROWS。"""
    def fake_search(keyword: str, limit: int, timeout: float):
        return [dict(r) for r in COMMUNITY_ROWS]

    monkeypatch.setattr("miruku.adapters.official_intel._search_by_keyword", fake_search)
    return COMMUNITY_ROWS


@pytest.fixture()
def official_down(monkeypatch):
    """B 站官号不可用。"""
    def down(*a, **k):
        raise OfficialIntelError("官号不可用")

    monkeypatch.setattr(isrc, "search_official", down)


# ----------------------------------------------------------------- 官方站


def test_jp_date_is_normalized_or_empty() -> None:
    """官方站日期是「2026年12月7日」这种写法，必须转成 YYYY-MM-DD；认不出就给空串。"""
    assert isrc._fmt_jp_date("2026年12月7日") == "2026-12-07"
    assert isrc._fmt_jp_date("2026年1月2日") == "2026-01-02"
    assert isrc._fmt_jp_date("昨天") == ""


def test_official_site_returns_latest_first_and_flags_matches(site) -> None:
    """官方站按发布日期倒序给最近几篇，命中的那条标 matched=True，不把没命中的删掉。"""
    hits = isrc.search_official_site("新曲", limit=5)
    assert [h.pubdate for h in hits] == ["2026-12-04", "2026-12-02"]
    assert hits[0].matched is True
    assert hits[1].matched is False
    assert all(h.tier == isrc.TIER_OFFICIAL for h in hits)


def test_official_site_does_not_dig_old_notices_by_keyword(site) -> None:
    """关键词不该把旧公告挖上来：站内维护通知常带「更新」，按它挑会压过本周内容。"""
    hits = isrc.search_official_site("完全不存在的关键词zzz", limit=2)
    assert [h.pubdate for h in hits] == ["2026-12-04", "2026-12-02"]
    assert all(h.matched is False for h in hits)


def test_official_site_failure_is_reported_not_hidden(monkeypatch) -> None:
    """官方站挂掉时 `collect` 里那条源标 ok=False，而不是静默少一层。"""
    def boom(timeout: float):
        raise isrc.IntelSourceError("官方情报站不可用")

    monkeypatch.setattr(isrc, "_fetch_official_site", boom)
    monkeypatch.setattr(isrc, "search_official", lambda *a, **k: [])
    data = isrc.collect("新曲", limit=3)
    states = {s["id"]: s for s in data["sources"]}
    assert states["official_site"]["ok"] is False
    assert "不可用" in states["official_site"]["note"]


# ----------------------------------------------------------------- B 站社区


def test_community_never_returns_official_accounts(community) -> None:
    """社区层里绝不能出现官号内容：官号归官方层，重复出现会让同一件事有两个来源。"""
    hits = isrc.search_community("版本更新", limit=5)
    assert hits, "应当有第三方结果"
    assert all(h.uid not in {552507635, 481648327} for h in hits)
    assert all(h.title != "官号新曲情报" for h in hits)


def test_community_requires_both_maimai_and_intel_words(community) -> None:
    """只有「舞萌向」没有「情报向」的手元视频不算情报；情报向词还必须在标题里。"""
    hits = isrc.search_community("版本更新", limit=5)
    titles = [h.title for h in hits]
    assert any("速报" in t for t in titles)
    assert not any("手元" in t for t in titles)
    assert not any("少女A" in t for t in titles), "简介里的「每日更新」不该让谱面视频进情报"


def test_community_hits_are_marked_third_party(community) -> None:
    """社区结果的 tier / source / matched 字段要能被引用话术区分。"""
    hits = isrc.search_community("版本更新", limit=5)
    top = hits[0]
    assert top.tier == isrc.TIER_THIRD_PARTY
    assert top.source.startswith("B站 UP：")
    assert top.matched is True
    assert top.url.startswith("https://www.bilibili.com/video/")


def test_community_query_always_carries_maimai_word(monkeypatch) -> None:
    """检索词里没有舞萌向词时要补上，否则搜回来的是整站视频。"""
    seen: list[str] = []

    def fake_search(keyword: str, limit: int, timeout: float):
        seen.append(keyword)
        return []

    monkeypatch.setattr("miruku.adapters.official_intel._search_by_keyword", fake_search)
    isrc.search_community("联动情报", limit=3)
    assert seen == ["舞萌DX 联动情报"]


def test_community_failure_is_reported(monkeypatch) -> None:
    """B 站社区接口报错时只让第三方层不可用，官方层照常返回。"""
    def boom(keyword: str, limit: int, timeout: float):
        raise isrc.BilibiliError("412")

    monkeypatch.setattr("miruku.adapters.official_intel._search_by_keyword", boom)
    monkeypatch.setattr(isrc, "search_official", lambda *a, **k: [])
    monkeypatch.setattr(isrc, "_fetch_official_site", lambda timeout: list(SITE_ROWS))
    data = isrc.collect("新曲", limit=3)
    states = {s["id"]: s for s in data["sources"]}
    assert states["bilibili_community"]["ok"] is False
    assert states["official_site"]["ok"] is True
    assert data["hits"], "官方站命中仍应返回"


# ----------------------------------------------------------------- 分层合并


def test_official_volume_does_not_squeeze_out_third_party(official_down, community, monkeypatch) -> None:
    """官方层一次给满 10 条时，第三方层不能被截断丢掉（合并后截断的典型 bug）。"""
    many = [
        {"date": f"2026年12月{d:02d}日", "title": f"新曲追加 第{d}报", "desc": "",
         "permalink": f"https://info-maimai.sega.jp/{d}/"}
        for d in range(1, 11)
    ]
    monkeypatch.setattr(isrc, "_fetch_official_site", lambda timeout: many)
    data = isrc.collect("新曲", limit=5)
    tiers = [h.tier for h in data["hits"]]
    assert isrc.TIER_THIRD_PARTY in tiers
    assert len(data["hits"]) <= 5 + 3


def test_official_hits_come_before_third_party(community, site, monkeypatch) -> None:
    """官方层整体排在第三方层前面：回答先看到权威来源。"""
    def fake_official(*a, **k):
        return [IntelItem(title="官号新曲情报", url="https://space.bilibili.com/552507635",
                          snippet="", uid=552507635, account="舞萌でらっくす公式", server="日服",
                          pubdate="2026-12-01")]

    monkeypatch.setattr(isrc, "search_official", fake_official)
    data = isrc.collect("新曲", limit=5)
    tiers = [h.tier for h in data["hits"]]
    assert tiers == sorted(tiers, key=lambda t: 0 if t == isrc.TIER_OFFICIAL else 1)


def test_third_party_off_hides_its_sources(site, monkeypatch) -> None:
    """关掉第三方层时，返回里连第三方源状态都不出现（与「第三方全挂了」分开）。"""
    monkeypatch.setattr(isrc, "search_official", lambda *a, **k: [])
    data = isrc.collect("新曲", limit=3, third_party=False,
                        wiki_sources={"a.md": {"captured_url": "https://example.com/a"}})
    ids = {s["id"] for s in data["sources"]}
    assert "bilibili_community" not in ids and "wiki_snapshot" not in ids
    assert data["background"] == []


def test_wiki_background_lists_registered_snapshots() -> None:
    """百科快照作为第三方背景：带出处、许可与抓取日期，不带「最新」语义。"""
    rows = isrc.wiki_background(
        {"x.md": {"title": "某条目", "captured_url": "https://example.com/x",
                  "license": "CC BY-SA 3.0", "fetched_at": "2026-12-07"}}
    )
    assert rows == [{
        "file": "x.md", "title": "某条目", "url": "https://example.com/x",
        "license": "CC BY-SA 3.0", "captured_at": "2026-12-07",
    }]


# ----------------------------------------------------------------- 工具层


def _ctx(**kwargs) -> ToolContext:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    return ToolContext(conn=conn, **kwargs)


def test_tool_returns_tiers_policy_and_background(monkeypatch) -> None:
    """工具返回要把层级、来源状态与口径一起给模型，否则回答里没法标注来源。"""
    ctx = _ctx(mock=True, wiki_sources={"x.md": {"title": "百科", "captured_url": "https://e.com/x",
                                                 "license": "CC BY-SA 3.0", "fetched_at": "2026-12-07"}})
    out = build_tools(ctx)["web_search"].handler(query="舞萌 新曲")
    assert out["ok"] is True
    assert "官方" in out["policy"] and "第三方" in out["policy"]
    tiers = {r["tier"] for r in out["results"]}
    assert tiers == {isrc.TIER_OFFICIAL, isrc.TIER_THIRD_PARTY}
    assert {s["id"] for s in out["sources"]} >= {"bilibili_official", "official_site", "wiki_snapshot"}
    assert out["background"][0]["captured_at"] == "2026-12-07"
    assert "未核实" in out["note"]


def test_tool_third_party_switch_follows_settings(monkeypatch) -> None:
    """`MIRUKU_INTEL_THIRD_PARTY=0` 时工具只回官方层。"""
    from miruku.config import Settings

    settings = Settings()
    settings.intel_third_party = False
    ctx = _ctx(mock=True, settings=settings)
    out = build_tools(ctx)["web_search"].handler(query="舞萌 新曲")
    assert out["ok"] is True
    assert {r["tier"] for r in out["results"]} == {isrc.TIER_OFFICIAL}


def test_tool_reports_failure_without_fabricating(monkeypatch) -> None:
    """两层都没结果时 ok=false 且不带 results；错误串不泄漏异常类名。"""
    ctx = _ctx()
    monkeypatch.setattr(ctx, "intel_search", lambda query, limit=5: {
        "hits": [],
        "sources": [{"id": "bilibili_official", "tier": "official", "name": "B站官号",
                     "ok": False, "count": 0, "note": "不可用（OfficialIntelError）"}],
        "background": [],
    })
    out = build_tools(ctx)["web_search"].handler(query="本周更新")
    assert out["ok"] is False
    assert "results" not in out
    assert "OfficialIntelError" not in out["error"]
    assert "没查到" in out["note"]
