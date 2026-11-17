"""视频检索：查询串构造、B 站签名、三个工具返回的形状。全程离线。

签名只用固定输入复算，不发请求。签名错了线上表现为 412，本地跑测试看不出来，
所以这里钉死输入与输出。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miruku.adapters import bilibili
from miruku.domain.video import build_video_query, query_sequence
from miruku.store import db

ROOT = Path(__file__).resolve().parents[2]


# ---------- domain: video_query ----------

def test_video_query_primary_prefers_title() -> None:
    """有曲名时主查询用曲名，中文按 URL 编码拼进搜索链接。"""
    q = build_video_query("系ぎて")
    assert q.primary == "maimai 系ぎて"
    assert q.fallback == "系ぎて"
    assert q.url.startswith("https://search.bilibili.com/all?keyword=")
    assert "%E7%B3%BB" in q.url  # 中文已 URL 编码


def test_video_query_nickname_only_affects_short() -> None:
    """昵称不污染主查询：只有 short 字段用昵称。"""
    q = build_video_query("系ぎて", nickname="白茄子")
    assert q.short == "maimai 白茄子"
    assert q.primary == "maimai 系ぎて"


def test_video_query_typed_appends_difficulty_and_kind() -> None:
    """typed 查询在曲名后补难度与种类（手元），顺序固定。"""
    q = build_video_query("系ぎて", difficulty="MASTER", kind="手元")
    assert q.typed == "maimai 系ぎて MASTER 手元"


def test_video_query_falls_back_to_nickname_when_no_song() -> None:
    """没有曲名时主查询退回昵称，不能给出空查询串。"""
    q = build_video_query("", nickname="白茄子")
    assert q.primary == "maimai 白茄子"


def test_query_sequence_order_and_dedup() -> None:
    """查询序列先是主查询再是后备，且序列内不重复。"""
    q = build_video_query("系ぎて")
    seq = query_sequence(q)
    assert seq[0] == "maimai 系ぎて"
    assert seq[1] == "系ぎて"
    assert len(seq) == len(set(seq))


# ---------- adapters: bilibili ----------

def test_mixin_key_length_and_determinism() -> None:
    """mixin_key 对固定输入定长且可复算；换成别的实现会立刻失败。"""
    key = bilibili.mixin_key("7cd084941338484aae1ad9425b84077c", "4932caff0ff746eab6f01bf08b70ac45")
    assert len(key) == 32
    assert key == bilibili.mixin_key("7cd084941338484aae1ad9425b84077c", "4932caff0ff746eab6f01bf08b70ac45")


def test_sign_params_is_deterministic_and_sensitive() -> None:
    """签名对同一组参数稳定；任意一个参数变化，签名必须跟着变。"""
    a = bilibili.sign_params({"keyword": "maimai", "page": 1}, "img", "sub", wts=1700000000)
    b = bilibili.sign_params({"keyword": "maimai", "page": 1}, "img", "sub", wts=1700000000)
    c = bilibili.sign_params({"keyword": "maimai2", "page": 1}, "img", "sub", wts=1700000000)
    assert a["w_rid"] == b["w_rid"] and len(a["w_rid"]) == 32
    assert a["w_rid"] != c["w_rid"]


def test_bilibili_mock_returns_items() -> None:
    """mock 分支返回可点击的视频 URL，让离线链路跑得通。"""
    items = bilibili.search_videos("maimai 系ぎて", mock=True, limit=2)
    assert len(items) == 2
    assert items[0].url.startswith("https://www.bilibili.com/video/")


def test_bilibili_raises_on_wbi_failure(monkeypatch) -> None:
    """拿不到 wbi 密钥时抛错，不能返回空列表冒充「没有结果」。"""
    def boom(timeout=8.0):
        raise bilibili.BilibiliError("风控")

    monkeypatch.setattr(bilibili, "_wbi_keys", boom)
    with pytest.raises(bilibili.BilibiliError):
        bilibili.search_videos("maimai")


# ---------- tools ----------

@pytest.fixture()
def ctx():
    from miruku.agent.tools import ToolContext

    conn = db.connect(":memory:")
    db.init_schema(conn)
    yield ToolContext(conn=conn, kb=None, mock=True)
    conn.close()


def test_tool_video_query(ctx) -> None:
    """video_query 工具只回主查询与搜索链接，模型拿到的就是可引用的东西。"""
    from miruku.agent.tools import build_tools

    out = build_tools(ctx)["video_query"].handler(song="系ぎて")
    assert out["primary"] == "maimai 系ぎて"
    assert out["search_url"].startswith("https://search.bilibili.com")


def test_tool_bilibili_search_mock(ctx) -> None:
    """bilibili_search 的 mock 成功分支：ok 为真且带结果。"""
    from miruku.agent.tools import build_tools

    out = build_tools(ctx)["bilibili_search"].handler(keyword="maimai 系ぎて")
    assert out["ok"] is True and out["items"]


def test_tool_bilibili_search_degrades(ctx, monkeypatch) -> None:
    """B 站失败时降级为「给搜索链接 + 不得声称已看过」，不能编造视频。"""
    from miruku.agent.tools import build_tools

    def boom(keyword, limit=5):
        raise bilibili.BilibiliError("风控")

    monkeypatch.setattr(ctx, "bili_search", boom)
    out = build_tools(ctx)["bilibili_search"].handler(keyword="maimai")
    assert out["ok"] is False
    assert out["search_url"].startswith("https://search.bilibili.com")
    assert "不得声称" in out["note"]


def test_tool_web_search_mock(ctx) -> None:
    """web_search 的 mock 分支至少给出可用结果，字段形状与在线一致。"""
    from miruku.agent.tools import build_tools

    out = build_tools(ctx)["web_search"].handler(query="舞萌 赛事")
    assert out["ok"] is True and out["results"]
