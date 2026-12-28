"""装配后的端到端链路：真实数据集 → 建库 → 工具 → 返回字段。

数据在 `data/raw/`（不入库），缺失时整组 skip，CI 与新克隆不会因此变红。
数字口径见 `docs/data.md §6`，算分定义见 `§4`。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miruku.config import Settings

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少 data/raw/dxdata_v1_site.json（先跑 uv run python scripts/bootstrap_data.py）"
)


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path_factory.mktemp("db") / "miruku.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    context = build_context(settings)
    yield context
    context.close()


def test_dataset_counts(ctx, full_local_dataset) -> None:
    """曲库与谱面数必须等于快照口径：1,817 曲 / 7,455 谱。"""
    assert ctx.conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0] == 1817
    assert ctx.conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0] == 7455


def test_patch_applied(ctx) -> None:
    """国服收录补丁生效后，被补的谱面 server_ids 含 cn。"""
    rows = ctx.conn.execute(
        "SELECT server_ids FROM sheets WHERE song_id=(SELECT id FROM songs WHERE title='Xaleid◆scopiX') AND type='dx' AND difficulty='remaster'"
    ).fetchone()
    assert rows is not None and "cn" in rows["server_ids"]


def test_current_version_is_magical(ctx) -> None:
    """当前版本取上线日最大者，快照里是 MAGiCAL。"""
    from miruku.store import repo

    assert repo.current_version(ctx.conn) == "MAGiCAL"


def test_system_prompt_layers(ctx) -> None:
    """系统提示词带上运行时事实与当前版本，模型不用猜版本名。"""
    assert "咪璐库" in ctx.system_prompt
    assert "运行时事实" in ctx.system_prompt
    assert "MAGiCAL" in ctx.system_prompt


def test_end_to_end_song_query(ctx) -> None:
    """查谱面链路：定数、物量、分服覆盖三个字段端到端可核对。"""
    out = ctx.tools["song_detail"].handler(title="系ぎて", difficulty="紫谱")
    assert out["found"] is True
    assert out["sheets"][0]["internal_level"] == 14.7
    assert out["sheets"][0]["note_count"] == 1200
    assert out["sheets"][0]["servers"] == "jp;intl;usa;cn"


def test_end_to_end_level_reverse(ctx, full_local_dataset) -> None:
    """定数反查按非宴谱口径计数，count 必须等于 rows 长度。"""
    out = ctx.tools["level_lookup"].handler(internal_level=14.6)
    # 按「国服有效定数」反查：这个夹具没有水鱼数据，走的是 KB 国服覆盖。
    # 原先按日服基线的 28 张里有 2 张国服定数不是 14.6，会落到各自真实档位。
    assert out["count"] == 26  # 非宴谱口径
    assert out["count"] == len(out["rows"])
    assert all(r["internal_level"] == 14.6 for r in out["rows"])


def test_end_to_end_alias(ctx) -> None:
    """别名查询首位命中 QZKago Requiem，说明别名层接进了工具链。"""
    out = ctx.tools["search_songs"].handler(keyword="白茄子")
    assert out["found"] is True
    assert out["candidates"][0]["title"] == "QZKago Requiem"


def test_end_to_end_rating(ctx) -> None:
    """13.7 / SSS / 100.3% 端到端算出 296，与 `docs/data.md §4.1` 一致。"""
    out = ctx.tools["calc_single_rating"].handler(internal_level=13.7, achievement_percent=100.3)
    assert out["rating"] == 296


def test_end_to_end_practice(ctx) -> None:
    """配练分档固定三档；没有全服数据时 avg_available 为 false。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=7000)
    assert out["target_rating"] == 7500
    # 分档按全服达成率；这个 fixture 没有 df_chart_stat，所以回落「按拟合/标称档位」
    assert [t["name"] for t in out["tiers"]] == ["稳分区", "主练区", "挑战区"]
    assert out["playable_range"]["high"] == 9.5
    assert out["avg_available"] is False


def test_theoretical_max_tool_is_per_server(ctx) -> None:
    """理论上限按服计算且分服标注来源：国服 16667，日服/国际服 16639。
    旧固定值 16668 不再出现，错误的 50×338 必须明显更高。
    """
    tool = ctx.tools["theoretical_max_rating"]
    cn = tool.handler()                      # 默认 cn
    assert cn["server"] == "cn"
    assert cn["max_rating"] == 16667
    assert cn["max_rating"] < 50 * 338        # 错误算法 50×338=16900 必须显著更高
    assert cn["max_rating"] != 16668          # 旧固定值不再使用
    assert "DXrating" in cn["data_source"]

    jp = tool.handler(server="jp")
    assert jp["server"] == "jp"
    assert jp["max_rating"] == 16639
    assert "DXrating" in jp["data_source"]

    intl = tool.handler(server="intl")
    assert intl["server"] == "intl"
    assert intl["max_rating"] == jp["max_rating"]   # 同一套 dxdata 定数

    # 内部字段一律不进模型可见输出
    for leaked in ("computed_from_local_snapshot", "delta", "b15_sum", "b15_pool"):
        assert leaked not in cn, f"{leaked} 不应暴露给模型"


def test_theoretical_max_diagnostics_are_internal(ctx) -> None:
    """诊断字段给 CLI 用：三服并列，且每服的 B15+B35 恰好等于上限。"""
    from miruku.agent.tools import theoretical_max_diagnostics

    diag = theoretical_max_diagnostics(ctx.tool_ctx)
    servers = diag["servers"]
    assert servers["jp"]["max_rating"] > 0
    assert "DXrating" in servers["jp"]["basis"]
    # B15/B35 两段之和必须等于总分（全量、无漏无重）
    for srv in ("cn", "jp", "intl"):
        d = servers[srv]
        assert d["b15_sum"] + d["b35_sum"] == d["max_rating"], srv


def test_official_ratings_yaml_is_gone() -> None:
    """16668 的旧常量文件已删；它若被读回，上限会悄悄变回错值。"""
    assert not (ROOT / "data" / "official" / "ratings.yaml").exists()


def test_kb_index_has_docs(ctx) -> None:
    """规则知识库能检索出条目，说明索引已随应用建好。"""
    hits = ctx.kb.search("宴谱算不算 Rating", k=3)
    assert hits

def test_alias_origin_note_is_indexed(ctx) -> None:
    """人工核对的别名来源必须进检索，且带上视频号，便于复核。"""
    hits = ctx.kb.search("中国人能飞 别名 由来", k=1)
    assert hits, "别名来源未进知识库索引"
    assert "混音" in hits[0][0].text
    assert "BV1jNGP6zEJP" in hits[0][0].text

def test_special_song_detail_does_not_crash(ctx) -> None:
    """宴 / BUDDY 这类特殊难度不能因排序键抛异常。"""
    out = ctx.tools["song_detail"].handler(title="[協]ラグトレイン")
    assert out["found"] is True
    assert out["sheets"], "特殊谱面应返回行"
    assert out["sheets"][0]["difficulty"] == "【協】"


def test_duplicate_title_returns_all(ctx) -> None:
    """同名曲（Link ×2）必须全部返回，并报出重复数。"""
    out = ctx.tools["song_detail"].handler(title="Link")
    assert out["found"] is True
    assert out["duplicate_count"] == 2
    assert len(out["songs"]) == 2


def test_special_prefix_search_prefers_special_song(ctx) -> None:
    """[協] 前缀不能被 normalize 吃掉，否则会落到普通曲。"""
    out = ctx.tools["search_songs"].handler(keyword="[協]ラグトレイン")
    assert out["found"] is True
    assert out["candidates"][0]["title"].startswith("[協]")


def test_sheet_stats_sums_consistently(ctx, full_local_dataset) -> None:
    """等级分布之和必须等于总数，两条路各算一遍对账。"""
    out = ctx.tools["sheet_stats"].handler(difficulty="紫谱")
    assert out["count"] == out["sum_of_levels"]
    assert out["count"] == 1793


def test_difficulty_not_found_flagged(ctx) -> None:
    """问不存在的难度要明确标记 difficulty_found=false，不能回空列表装正常。"""
    out = ctx.tools["song_detail"].handler(title="B.B.K.K.B.K.K.", difficulty="remaster")
    first = out["songs"][0]
    assert first["difficulty_found"] is False
    assert first["available_difficulties"]

def test_practice_catalog_includes_real_songs(ctx) -> None:
    """推荐曲目必须落在可打区间内，且计划文本带出候选段落。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=7000)
    assert set(out["songs"]) == {"稳分区", "主练区", "挑战区"}
    items = [i for v in out["songs"].values() for i in v]
    assert items, "三档都没有候选曲目"
    low, high = out["playable_range"]["low"], out["playable_range"]["high"]
    for item in items:
        assert low <= item["internal_level"] <= high + 1e-9, (item["title"], item["internal_level"], low, high)
    assert "候选曲目" in out["plan_text"]

def test_practice_songs_are_region_filtered(ctx) -> None:
    """非国服云集曲目不许进推荐：Absolute Queen 只有 jp;intl;usa。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=14690, target_rating=15000)
    items = [i for v in out["songs"].values() for i in v]
    assert items
    for item in items:
        assert "cn" in item["servers"].split(";"), f"{item['title']} 未收录国服却进了推荐"
    assert "Absolute Queen" not in [i["title"] for i in items]

def test_service_region_is_per_request(ctx) -> None:
    """地区是请求私有的：每次调用克隆 ToolContext，共享 ctx 永不被改写。"""
    from miruku.service import ChatService

    observed = []

    class _Rec:
        name = "rec"

        def complete(self, messages, tools):
            observed.append(len(messages))
            return {"content": "ok", "tool_calls": []}

    svc = ChatService(ctx=ctx, backend_factory=lambda s: _Rec())
    before = ctx.tool_ctx.region_server
    svc.ask("hi", "r1", region="jp")
    assert ctx.tool_ctx.region_server == before, "共享 ctx 不应被改写"

    # 请求私有上下文各自带自己的服
    cn_ctx, _cn_tools = svc._request_ctx(None)
    jp_ctx, jp_tools = svc._request_ctx("jp")
    assert cn_ctx.region_server == before
    assert jp_ctx.region_server == "jp"
    # 工具字典绑定的是那一次的请求上下文（sheet_stats 默认用 ctx.region_server）
    assert jp_tools["sheet_stats"].handler(difficulty="紫谱")["server"] == "jp"
    assert cn_ctx is not jp_ctx

def test_pick_dataset_rejects_corrupt_json(tmp_path) -> None:
    """半截 JSON（曾出现 118KB 截断）不能被当成数据源；有完好文件时必须选完好的。"""
    import json

    from miruku.app import _pick_dataset, _valid_dataset
    from miruku.config import Settings

    corrupt = tmp_path / "site.json"
    corrupt.write_text(
        '{"songs": [{"id": "1", "sheets": []}], "pad": "' + "x" * 3_100_000,
        encoding="utf-8",
    )
    assert _valid_dataset(corrupt) is False

    settings = Settings(
        _env_file=None,
        data_source="site",
        site_path=corrupt,
        dxdata_path=tmp_path / "none-official.json",
        github_path=tmp_path / "none-github.json",
        v2_compact_path=tmp_path / "none-v2.json",
    )
    assert _pick_dataset(settings) is None

    good = tmp_path / "site-good.json"
    good.write_text(
        json.dumps({"songs": [{"id": "1", "sheets": []}], "pad": "x" * 3_100_000}),
        encoding="utf-8",
    )
    settings.site_path = good
    assert _pick_dataset(settings) == good


def test_pick_dataset_unknown_source_falls_back_to_auto(tmp_path) -> None:
    """非法 data_source 回落 auto，不因为拼错就没有数据源。"""
    import json

    from miruku.app import _pick_dataset
    from miruku.config import Settings

    good = tmp_path / "site-good.json"
    good.write_text(
        json.dumps({"songs": [{"id": "1", "sheets": []}], "pad": "x" * 3_100_000}),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        data_source="unknown",
        site_path=good,
        dxdata_path=tmp_path / "none-official.json",
        github_path=tmp_path / "none-github.json",
        v2_compact_path=tmp_path / "none-v2.json",
    )
    assert _pick_dataset(settings) == good

def test_cn_catalog_and_version_dimension(ctx, full_local_dataset) -> None:
    """国服曲库已入库：cn_songs 有量，song_detail 带得出国服版本名。"""
    from miruku.store import repo

    count = ctx.conn.execute("SELECT COUNT(*) FROM cn_songs").fetchone()[0]
    assert count > 1200
    versions = dict(repo.cn_versions(ctx.conn))
    assert "舞萌DX" in versions
    out = ctx.tools["song_detail"].handler(title="HOT LIMIT")
    assert out["cn_version"] == "舞萌DX"

def test_practice_cap_is_deterministic(ctx) -> None:
    """可打上限由代码算：Rating 14690 恒为 14.3，只有用户明说等级才覆盖。"""
    default = ctx.tools["practice_catalog"].handler(current_rating=14690, target_rating=15000)
    assert default["level_cap"] == 14.3
    assert default["level_cap_source"] == "policy"
    # 推荐条件 = 标称 ≥ SSS+ 达标所需、拟合 ≤ cap；分档由全服达成率决定（此 fixture 无 df → 回落）
    assert default["playable_range"] == {"low": 13.4, "high": 14.3}
    assert [t["name"] for t in default["tiers"]] == ["稳分区", "主练区", "挑战区"]

    user = ctx.tools["practice_catalog"].handler(current_rating=14690, target_rating=15000, user_level=13)
    assert user["level_cap"] == 13.3
    assert user["level_cap_source"] == "user"

def test_practice_focus_filters_by_tag(ctx, full_local_dataset) -> None:
    """focus 必须真的按标签过滤；只有登记在 focus_fallback_bands 的档位允许全库补位。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=12000, focus="交互")
    assert "交互" in out["focus_used"]
    items = [i for v in out["songs"].values() for i in v]
    assert items
    relaxed = set(out["fallback_bands"]) if "fallback_bands" in out else set(out["focus_fallback_bands"])
    names = ",".join("?" * len(out["focus_used"]))
    for tier, songs in out["songs"].items():
        if tier in relaxed or "全部档位" in relaxed:
            continue
        for item in songs:
            n = ctx.conn.execute(
                "SELECT COUNT(*) FROM tag_sheets ts JOIN tags t ON t.id = ts.tag_id "
                f"WHERE t.name IN ({names}) AND ts.song_id = (SELECT id FROM songs WHERE title = ?)",
                (*out["focus_used"], item["title"]),
            ).fetchone()[0]
            assert n > 0, f"{item['title']} 没有 focus 标签却被推荐（{tier} 未登记放宽）"


def test_practice_infeasible_still_recommends_near_cap(ctx, full_local_dataset) -> None:
    """目标超过可打上限时仍给上限附近的候选，三档不能全空。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=16000)
    assert out["feasible"] is False
    low, high = out["playable_range"]["low"], out["playable_range"]["high"]
    assert low <= high
    items = [i for values in out["songs"].values() for i in values]
    assert items, "目标不可行时仍应按上限附近推荐"
    for item in items:
        assert item["internal_level"] >= low - 1e-9
        hardness = item["fit_level"] if item["fit_level"] is not None else item["internal_level"]
        assert hardness <= high + 1e-9


def test_practice_non_cn_discloses_cn_fit_source(ctx, full_local_dataset) -> None:
    """查非国服：候选只含该服收录，并说明拟合来自国服样本。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=14000, server="jp")
    assert "仅列 jp 已收录" in out["plan_text"]
    assert "水鱼国服样本" in out["plan_text"]
    items = [i for values in out["songs"].values() for i in values]
    assert items
    assert all("jp" in item["servers"].split(";") for item in items)


def test_practice_without_focus_has_no_tag_filter(ctx, full_local_dataset) -> None:
    """未指定 focus 时不检索标签、不产生补位记录，候选按全库排序。"""
    out = ctx.tools["practice_catalog"].handler(current_rating=10000)
    assert out["focus_used"] == []
    assert out["focus_fallback_bands"] == []
    assert out["tags"] == []
    assert any(out["songs"].values())


def test_practice_more_real_dataset_skips_seen(ctx, full_local_dataset) -> None:
    """真实数据下追问「再推荐几首」不重复上一批，并报出跳过的条数。

    这个夹具的水鱼 chart_stats 是空的，所以只钉「不重复 + 批次计数」；
    「某档推完」的场景由 `test_practice_more.py` 用带全服达成率的小库覆盖。
    """
    from dataclasses import replace

    from miruku.agent.tools import build_tools
    from miruku.domain.practice import RecommendationLedger

    tool = build_tools(
        replace(ctx.tool_ctx, practice_ledger=RecommendationLedger())
    )["practice_catalog"]
    first = tool.handler(current_rating=14000, target_rating=15000)
    second = tool.handler(current_rating=14000, target_rating=15000)

    a = [i["title"] for songs in first["songs"].values() for i in songs]
    b = [i["title"] for songs in second["songs"].values() for i in songs]
    assert a and b
    assert set(a).isdisjoint(b), "第二批又推了第一批的曲目"
    assert second["batch"] == 2 and second["skipped_seen"] == len(a)
    assert second["tiers_exhausted"] == []
    assert all(len(songs) == 3 for songs in second["songs"].values())


def test_ap_requires_full_combo(ctx) -> None:
    """98% 却传 AP 时按非 AP 算：AP 加成只在满达成率时给。"""
    tools = ctx.tools
    a = tools["calc_single_rating"].handler(internal_level=13.7, achievement_percent=98.0, is_ap=True)
    b = tools["calc_single_rating"].handler(internal_level=13.7, achievement_percent=98.0, is_ap=False)
    assert a["rating"] == b["rating"] and a["ap_bonus"] == 0
    c = tools["calc_single_rating"].handler(internal_level=13.7, achievement_percent=100.5, is_ap=True)
    assert c["ap_bonus"] == 1

def test_b50_summary_uses_snapshot(ctx) -> None:
    """有快照时 b50_summary 返回两段张数与和；总数必须等于 B15+B35。

    快照由本用例自己写：`ctx` 是临时库，以前这里按「本机没有水鱼成绩快照」skip，
    结果这条恒等式在 CI 里从来没被执行过——skip 条件挂在临时库上，和本机有没有同步无关。
    """
    from miruku.store import divingfish as df_store

    subject = "ref:qa-b50-test"
    new_records = [
        {"song_id": 9100 + i, "type": "DX", "title": f"qa-new-{i}", "level_index": 4,
         "level": "14", "level_label": "Master", "achievements": 100.5, "ra": 300 - i}
        for i in range(3)
    ]
    old_records = [
        {"song_id": 9200 + i, "type": "DX", "title": f"qa-old-{i}", "level_index": 3,
         "level": "13", "level_label": "Master", "achievements": 99.0, "ra": 280 - i}
        for i in range(3)
    ]
    # is_new 由 df_music 提供（水鱼口径），不是 records 里自己带的
    for i, is_new in [(0, 1), (1, 1), (2, 1)]:
        ctx.conn.execute(
            "INSERT OR REPLACE INTO df_music(song_id, type, title, version, is_new) VALUES (?,?,?,?,?)",
            (9100 + i, "DX", f"qa-new-{i}", "qa-version", is_new),
        )
    for i, is_new in [(0, 0), (1, 0), (2, 0)]:
        ctx.conn.execute(
            "INSERT OR REPLACE INTO df_music(song_id, type, title, version, is_new) VALUES (?,?,?,?,?)",
            (9200 + i, "DX", f"qa-old-{i}", "qa-version", is_new),
        )
    ctx.conn.commit()
    df_store.add_player_snapshot(
        ctx.conn, "qa-player", {"rating": 1737, "records": new_records + old_records}, subject=subject
    )

    old_subject = ctx.tool_ctx.subject_ref
    ctx.tool_ctx.subject_ref = subject
    try:
        out = ctx.tools["b50_summary"].handler()
    finally:
        ctx.tool_ctx.subject_ref = old_subject

    assert out["available"] is True
    assert out["b15_count"] == 3 and out["b35_count"] == 3
    assert out["rating_total"] == out["b15_sum"] + out["b35_sum"]
    assert out["rating_total"] == (300 + 299 + 298) + (280 + 279 + 278)

def test_update_score_blocked_by_default(ctx) -> None:
    """写成绩默认关闭：返回 blocked，而不是静默写库。"""
    out = ctx.tools["update_score"].handler(title="系ぎて", type="DX", level_index=4, achievements=100.5)
    assert out["ok"] is False and out.get("blocked") is True


def test_update_score_preview_requires_confirm(ctx, full_local_dataset, monkeypatch) -> None:
    """开启写入后不带 confirm 只回预览，不发写请求。

    update_score 会校验水鱼 client_id，这里显式注入假值，避免依赖开发机的 `.env`。
    """
    monkeypatch.setenv("MIRUKU_DIVINGFISH_CLIENT_ID", "test-client-id")
    old_write, old_subject = ctx.tool_ctx.enable_write, ctx.tool_ctx.subject_ref
    ctx.tool_ctx.enable_write, ctx.tool_ctx.subject_ref = True, "ref:test"
    try:
        out = ctx.tools["update_score"].handler(title="系ぎて", type="DX", level_index=4, achievements=100.5)
        assert out["stage"] == "confirm_required"
        assert out["preview"]["row"]["achievements"] == 100.5
    finally:
        ctx.tool_ctx.enable_write, ctx.tool_ctx.subject_ref = old_write, old_subject


def test_required_achievement_returns_actual_rating(ctx) -> None:
    """反推的达成率是档位下界，必须同时给出实际分数：14.0 / 目标 300 实际是 302。

    只返回 percent 时模型会自己乘，实测说出「刚好拿到 300」——对不上工具。
    """
    out = ctx.tools["required_achievement"].handler(internal_level=14.0, target_rating=300)
    assert out["possible"] is True
    assert out["grade"] == "SSS" and out["percent"] == 100.0
    assert out["rating_at_percent"] == 302
    assert out["rating_at_percent"] >= 300
    # 公式由工具给：不给的话模型会自己编一个（实测出现过「定数 × 达成率系数 × 100」）
    assert out["formula"] == "floor(14 × 21.6 × 1) = 302"
    assert "rating_at_percent" in out["note"] and "formula" in out["note"]


def test_required_achievement_unreachable_returns_cap_scores(ctx) -> None:
    """够不到目标时把封顶分数直接给出来，别让模型自己乘。"""
    out = ctx.tools["required_achievement"].handler(internal_level=12.0, target_rating=400)
    assert out["possible"] is False
    assert out["max_rating"] == 270  # floor(12.0 × 22.4 × 1.005)
    assert out["max_rating_with_ap"] == 271
    assert "max_rating_with_ap" in out["note"]