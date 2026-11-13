"""练习目录的纯函数部分：可打区间、达标线、分档、默认目标与上限推导。

分档依据见 `docs/data.md §4.4`；本文件不碰 DB。
"""

from __future__ import annotations

from miruku.domain.practice import (
    TIERS,
    build_practice_plan,
    default_target,
    level_cap_for_rating,
    level_cap_from_level,
    r1,
    rating_estimate_for_level,
)


def test_playable_range_anchored_on_sssp_need() -> None:
    """可打区间下限锚在 SSS+ 达标所需定数，上限是可打上限。"""
    plan = build_practice_plan(14000, 15000, level_cap=level_cap_for_rating(14000))
    assert level_cap_for_rating(14000) == 14.3
    # 目标平均线 300 → SSS+ 精确需要 13.326，向上取 13.4（13.3 只有 299 分）
    assert plan.need_sssp == 13.4
    assert plan.need_sss == 13.9
    assert plan.target_line == 300
    assert (plan.low, plan.high) == (13.4, 14.3)
    assert plan.feasible is True


def test_g20_range_anchored_on_sssp_need() -> None:
    """目标 7000→7500 时 SSS+ 需要 6.7，区间与定数对照表随之确定。"""
    plan = build_practice_plan(7000, 7500, level_cap=9.5)
    assert plan.feasible is True
    assert plan.need_sssp == 6.7
    assert (plan.low, plan.high) == (6.7, 9.5)
    assert plan.target_line == 150
    assert dict(plan.table)[6.7] == 133


def test_tiers_are_achievement_based() -> None:
    """三档由全服达成率阈值定义，正文要写出 99% 与 100% 两个界线。"""
    plan = build_practice_plan(14000, 15000, level_cap=14.3)
    assert plan.tiers == TIERS
    assert [t.name for t in plan.tiers] == ["稳分区", "主练区", "挑战区"]
    assert "全服达成率" in plan.plan_text
    assert "99%" in plan.plan_text and "100%" in plan.plan_text


def test_infeasible_when_sssp_need_exceeds_cap() -> None:
    """SSS+ 都需要超过上限时判不可行，正文提示偏难。"""
    plan = build_practice_plan(7000, 7500, level_cap=5.0)
    assert plan.feasible is False
    assert "偏难" in plan.plan_text
    assert plan.low <= plan.high


def test_case_g21_cap_135_anchor() -> None:
    """复现原 bot 在 cap=13.5 时的区间，用于差异归因。"""
    plan = build_practice_plan(14000, 15000, level_cap=13.5)
    assert (plan.low, plan.high) == (13.4, 13.5)


def test_default_target_follows_prompt() -> None:
    """默认目标：低于 12000 加 500，否则加 1000。"""
    assert default_target(7000) == 7500
    assert default_target(11999) == 12499
    assert default_target(12000) == 13000


def test_level_cap_segments() -> None:
    """可打上限按 Rating 分段，段内恒定。"""
    cases = {
        0: 8.5, 6999: 8.5, 7000: 9.5, 7999: 9.5, 8000: 10.5, 9999: 10.5,
        10000: 12.0, 11999: 12.0, 12000: 13.5, 13499: 13.5, 13500: 14.3,
        14000: 14.3, 14999: 14.3, 15000: 15.0, 20000: 15.0,
    }
    for rating, cap in cases.items():
        assert level_cap_for_rating(rating) == cap, rating


def test_level_to_rating_estimate() -> None:
    """等级到 Rating 的估计表；无法解析的等级返回 None。"""
    assert rating_estimate_for_level(4) == 4000
    assert rating_estimate_for_level(8) == 6000
    assert rating_estimate_for_level(10) == 8500
    assert rating_estimate_for_level(12) == 11000
    assert rating_estimate_for_level(13) == 12500
    assert rating_estimate_for_level(14) == 14000
    assert rating_estimate_for_level("14+") == 14500
    assert rating_estimate_for_level("abc") is None


def test_level_cap_from_level() -> None:
    """只给等级时上限 = 等级 + 0.3。"""
    assert level_cap_from_level(10) == 10.3
    assert level_cap_from_level(13) == 13.3


def test_cap_autoderive_when_missing() -> None:
    """没传上限时按当前 Rating 推导，并在正文标明是参考值。"""
    plan = build_practice_plan(14000, 15000)
    # 14000/50/20.8+0.8 = 14.261 -> 14.3
    assert plan.level_cap == 14.3
    assert "参考上限" in plan.plan_text


def test_focus_expansion() -> None:
    """练习重点标签展开成检索词，拼进查询串。"""
    plan = build_practice_plan(8000, 8600, level_cap=10.5, focus="交互")
    assert plan.tags == ("交互", "散打", "错位")
    assert plan.query.startswith("交互 散打 错位 MASTER 定数")


def test_focus_unknown_token_kept() -> None:
    """不认识的标签原样保留，不能静默丢掉。"""
    plan = build_practice_plan(8000, 8600, level_cap=10.5, focus="滑键")
    assert plan.tags == ("滑键",)


def test_focus_default_is_no_filter() -> None:
    """未指定重点时不加默认标签：标签检索只在用户明确要求时发生。"""
    plan = build_practice_plan(8000, 8600, level_cap=10.5)
    assert plan.tags == ()
    assert plan.query.startswith("MASTER 定数")
    assert not any(line.startswith("练习重点标签：") for line in plan.plan_text.splitlines())
    assert "未指定练习重点标签" in plan.plan_text


def test_target_not_above_current() -> None:
    """目标不高于当前时差值为 0，正文说「稳住」。"""
    plan = build_practice_plan(12000, 11000, level_cap=12.0)
    assert plan.delta == 0
    assert "稳住" in plan.plan_text


def test_js_round_semantics() -> None:
    """取整按 TS 的 Math.round：.5 向上。Python 的银行家舍入会差一档。"""
    assert r1(0.25) == 0.3
    assert r1(0.35) == 0.4


def test_plan_marks_levels_above_cap() -> None:
    """所需定数超过全库上限时标注不可达，不能写出 ≥15.1 这种值。"""
    plan = build_practice_plan(15000, 16000)
    assert "≥15.1" not in plan.plan_text
    assert "超过全库上限" in plan.plan_text
    assert "14.8" in plan.plan_text
