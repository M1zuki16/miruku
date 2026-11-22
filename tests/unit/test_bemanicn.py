"""BEMANICN 街机地图适配器与 `arcade_lookup` 工具，全部离线。

解析只认 Inertia 的 `shop` 字段；索引缺失时工具说明怎么生成，不返回空列表冒充结果。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from miruku.adapters import bemanicn as bn

#: 与站点真实结构一致的夹具（值为改写过的假数据）
SHOP_A = {
    "id": 1,
    "name": "测试机厅A",
    "address": "江宁路77号",
    "city_code": "310100000000",
    "county_code": "310106000000",
    "status": 1,
    "start_time": 10,
    "end_time": 26,
    "price": 1,
    "transport": "地铁2号线",
    "arcades": [
        {"title_id": 1, "quantity": 9, "version": "舞萌DX2025", "coin": 5, "eacoin": 0, "comment": ""},
        {"title_id": 3, "quantity": 5, "version": "中二节奏2026", "coin": 5, "eacoin": 0, "comment": ""},
    ],
}
SHOP_B = {
    "id": 2,
    "name": "测试机厅B",
    "address": "朝阳路1号",
    "city_code": "110100000000",
    "county_code": "110105000000",
    "status": 1,
    "start_time": 9,
    "end_time": 22,
    "price": 2,
    "transport": "",
    "arcades": [{"title_id": 1, "quantity": 2, "version": "国行2026", "coin": 4, "eacoin": 0}],
}
SHOP_CLOSED = {**SHOP_A, "id": 3, "name": "已关店", "status": 0}
SHOP_NO_MAIMAI = {**SHOP_A, "id": 4, "name": "只有中二", "arcades": [{"title_id": 3, "quantity": 4}]}


def _rows() -> list[dict]:
    """四家店：正常、异地、已关店、只有中二，用于过滤与排序断言。"""
    return [
        bn.parse_shop(SHOP_A, city="上海市", county="静安区").to_dict(),
        bn.parse_shop(SHOP_B, city="北京市", county="朝阳区").to_dict(),
        bn.parse_shop(SHOP_CLOSED, city="上海市", county="静安区").to_dict(),
        bn.parse_shop(SHOP_NO_MAIMAI, city="上海市", county="静安区").to_dict(),
    ]


def test_parse_shop_fields_and_maimai_count() -> None:
    """parse_shop 只搬运输入字段：机台数、版本、币价、URL 都来自 payload。"""
    shop = bn.parse_shop(SHOP_A, city="上海市", county="静安区")
    assert shop.id == 1 and shop.name == "测试机厅A"
    assert shop.city == "上海市" and shop.county == "静安区"
    assert shop.maimai_count == 9
    assert shop.maimai[0].version == "舞萌DX2025" and shop.maimai[0].coin == 5
    assert shop.url == "https://map.bemanicn.com/s/1"
    assert shop.to_dict()["maimai_count"] == 9


def test_parse_shop_rejects_bad_payload() -> None:
    """payload 缺字段时抛错，不落半截数据。"""
    with pytest.raises(bn.BemanicnError):
        bn.parse_shop({"name": "缺 id"})


def test_search_index_city_filter() -> None:
    """城市过滤排除关店与无舞萌店。"""
    rows = bn.search_index(_rows(), city="上海", limit=5)
    assert {r["name"] for r in rows} == {"测试机厅A"}          # 关闭店/无舞萌店被排除
    assert bn.search_index(_rows(), city="北京")[0]["name"] == "测试机厅B"


def test_search_index_keyword_and_flags() -> None:
    """关键词能命中地址；「只有中二」「已关店」在默认视图里不出现。"""
    assert [r["name"] for r in bn.search_index(_rows(), keyword="朝阳")] == ["测试机厅B"]
    # only_maimai=False 时，只有中二节奏的店也会出现
    names = {r["name"] for r in bn.search_index(_rows(), only_maimai=False, city="上海")}
    assert "只有中二" in names
    # only_open=False 时关闭店出现
    names2 = {r["name"] for r in bn.search_index(_rows(), only_open=False, city="上海")}
    assert "已关店" in names2


def test_search_index_sorted_by_maimai_count() -> None:
    """结果按机台数降序，机台多的店排前面。"""
    rows = bn.search_index(_rows(), only_maimai=True, only_open=True, limit=9)
    counts = [int(r["maimai_count"]) for r in rows]
    assert counts == sorted(counts, reverse=True)


def _tool(tmp_path: Path, with_index: bool):
    from miruku.agent.tools import ToolContext, build_tools
    from miruku.config import Settings

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    index = tmp_path / "arcades.json"
    if with_index:
        index.write_text(
            json.dumps({"meta": {"fetched_at": "2026-12-05T23:55:51+0800", "shops": 4},
                        "shops": _rows()}, ensure_ascii=False),
            encoding="utf-8",
        )
    settings = Settings(arcade_index_path=index)
    ctx = ToolContext(conn=conn, settings=settings)
    return build_tools(ctx)["arcade_lookup"]


def test_tool_reports_unavailable_without_index(tmp_path) -> None:
    """没有索引时工具回 available=false 并点名 arcade_sync，不留空字段。"""
    tool = _tool(tmp_path, with_index=False)
    out = tool.handler(city="上海")
    assert out["available"] is False
    assert "arcade_sync" in out["note"]
    assert "shops" not in out


def test_tool_returns_shops_with_source(tmp_path) -> None:
    """有索引时工具带回来源、更新时间与店铺字段，字段名与索引一致。"""
    tool = _tool(tmp_path, with_index=True)
    out = tool.handler(city="上海", limit=5)
    assert out["available"] is True
    assert out["source"].startswith("BEMANICN")
    assert out["index_updated_at"] == "2026-12-05T23:55:51+0800"
    assert out["count"] == 1
    shop = out["shops"][0]
    assert shop["name"] == "测试机厅A"
    assert shop["maimai_count"] == 9
    assert shop["maimai"][0]["version"] == "舞萌DX2025"
    assert shop["hours"] == "10-26"
    assert shop["url"].endswith("/s/1")


def test_index_meta_and_load(tmp_path) -> None:
    """索引不存在或损坏时返回空列表与空 meta，不抛错。"""
    index = tmp_path / "a.json"
    assert bn.load_index(index) == [] and bn.index_meta(index) == {}
    index.write_text("not json", encoding="utf-8")
    assert bn.load_index(index) == []

def test_city_match_does_not_false_positive_on_address() -> None:
    """城市匹配只看城市字段，不看地址：上海不能命中「郑州…大上海城店」。"""
    row = bn.parse_shop({**SHOP_A, "id": 9, "name": "风云再起郑州大上海城店",
                         "address": "大上海城", "city_code": "410100000000"}, city="郑州市").to_dict()
    assert bn.search_index([row], city="上海") == []
    assert [r["name"] for r in bn.search_index([row], city="郑州")] == ["风云再起郑州大上海城店"]
    # 区县名也能命中
    assert [r["name"] for r in bn.search_index(_rows(), city="静安")] == ["测试机厅A"]


def test_arcade_lookup_without_injected_settings() -> None:
    """没注入 settings 时回退 get_settings()，不能抛 NameError。"""
    from miruku.agent.tools import ToolContext, build_tools

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    ctx = ToolContext(conn=conn, settings=None)
    out = build_tools(ctx)["arcade_lookup"].handler(city="上海")
    assert isinstance(out, dict)
    assert "available" in out
