"""推分档位与候选排序，纯函数不碰 DB。

口径：区间 = [SSS+ 达标所需, 可打上限]；分档 = 全服达成率（≥100 稳 / 99–100 主练 /
<99 挑战），没有全服数据时按拟合定数对照达标评级。
"""

from __future__ import annotations

from miruku.domain.practice import (
    TIERS,
    Candidate,
    classify_tier,
    rank_tier,
)


def _c(
    title: str,
    level: float,
    fit: float | None = None,
    avg: float | None = None,
    diff: str = "MASTER",
) -> Candidate:
    """造一个候选，可带拟合定数与全服达成率。"""
    return Candidate(
        title=title,
        type="DX",
        difficulty=diff,
        level_text=str(level),
        internal_level=level,
        fit_level=fit,
        fit_count=(30000 if fit is not None else None),
        avg_achievement=avg,
    )


# --------------------------------------------------------------- 分档：全服达成率


def test_tier_by_server_achievement() -> None:
    """全服达成率决定档位，边界值归高档：100.0 算稳区，99.0 算主练。"""
    assert classify_tier(_c("A", 14.0, 13.4, 100.4), 13.3, 13.9) == "稳分区"
    assert classify_tier(_c("B", 14.0, 13.4, 100.0), 13.3, 13.9) == "稳分区"
    assert classify_tier(_c("C", 14.0, 13.4, 99.99), 13.3, 13.9) == "主练区"
    assert classify_tier(_c("D", 14.0, 13.4, 99.0), 13.3, 13.9) == "主练区"
    assert classify_tier(_c("E", 14.0, 13.4, 98.99), 13.3, 13.9) == "挑战区"
    assert classify_tier(_c("F", 9.9, 9.2, 92.4), 13.3, 13.9) == "挑战区"


def test_high_level_but_low_achievement_is_challenge() -> None:
    """定数高但全服只有 S / S+ 的谱面进挑战区，这正是「推荐过难」的修复点。"""
    hard = _c("标称高但很难打", 14.7, 13.9, 92.4)
    easy = _c("标称更低但好打", 13.6, 13.2, 100.4)
    assert classify_tier(hard, 13.3, 13.9) == "挑战区"
    assert classify_tier(easy, 13.3, 13.9) == "稳分区"


def test_without_server_achievement_falls_back_to_fit() -> None:
    """没有 chart_stats 时按拟合定数对照达标评级分档。"""
    assert classify_tier(_c("稳", 14.0, 13.2), 13.3, 13.9) == "稳分区"
    assert classify_tier(_c("主练", 14.0, 13.8), 13.3, 13.9) == "主练区"
    assert classify_tier(_c("挑战", 14.0, 14.2), 13.3, 13.9) == "挑战区"
    # 没有拟合定数 → 用标称
    assert classify_tier(_c("无拟合", 13.2), 13.3, 13.9) == "稳分区"


# --------------------------------------------------------------- 档内排序


def test_rank_prefers_higher_server_achievement() -> None:
    """同档内先看全服达成率，越高越靠前，依据标为 avg。"""
    cands = [
        _c("达成率低", 14.0, 13.4, 100.1),
        _c("达成率高", 14.0, 13.4, 100.6),
        _c("中间", 14.0, 13.4, 100.3),
    ]
    picked = rank_tier(cands, "稳分区", 13.3, 13.9)
    assert [c.title for c, _ in picked] == ["达成率高", "中间", "达成率低"]
    assert all(basis == "avg" for _, basis in picked)


def test_rank_breaks_tie_by_fit_delta() -> None:
    """达成率相同时，拟合比标称低得多的排前面：标称高、实际好打。"""
    cands = [
        _c("普通", 14.2, 14.20, 100.2),
        _c("标称高实际简单", 14.5, 13.80, 100.2),
        _c("次优", 14.4, 13.95, 100.2),
    ]
    picked = rank_tier(cands, "稳分区", 13.3, 13.9)
    assert [c.title for c, _ in picked] == ["标称高实际简单", "次优", "普通"]


def test_rank_without_avg_falls_back_to_fit_delta() -> None:
    """没有全服数据时按「拟合 − 标称」升序，依据标为 nominal。"""
    cands = [
        _c("难", 14.3, 14.35),     # Δ +0.05
        _c("中", 14.5, 14.60),     # Δ +0.10
        _c("易", 15.0, 14.95),     # Δ −0.05
    ]
    picked = rank_tier(cands, "挑战区", 13.3, 13.9)
    assert [c.title for c, _ in picked] == ["易", "难", "中"]
    assert all(basis == "nominal" for _, basis in picked)


def test_rank_keeps_scored_candidates_first() -> None:
    """有全服数据的候选一律排在没有数据的前面。"""
    cands = [_c("无数据", 14.0, 13.9, None), _c("有数据", 14.0, 13.9, 99.9)]
    picked = rank_tier(cands, "主练区", 13.3, 13.9)
    assert [c.title for c, _ in picked] == ["有数据", "无数据"]


def test_rank_limit_and_dedup() -> None:
    """同一首只出一张（难度不同也算重复），并按 limit 截断。"""
    cands = [
        _c("X", 14.0, 13.5, 100.4),
        _c("X", 14.0, 13.5, 100.4, diff="Re:MASTER"),
        _c("Y", 13.9, 13.4, 100.2),
    ]
    picked = rank_tier(cands, "稳分区", 13.3, 13.9, limit=2)
    assert [c.title for c, _ in picked] == ["X", "Y"]


def test_rank_ignores_other_tiers() -> None:
    """只挑本档：挑战档的谱面不会混进稳分区。"""
    cands = [_c("稳", 14.0, 13.4, 100.4), _c("挑战", 14.0, 13.4, 92.0)]
    picked = rank_tier(cands, "稳分区", 13.3, 13.9)
    assert [c.title for c, _ in picked] == ["稳"]


def test_tiers_are_contiguous_and_named() -> None:
    """三档区间连续、不重叠，边界归属明确。"""
    assert [t.name for t in TIERS] == ["稳分区", "主练区", "挑战区"]
    assert TIERS[0].contains_avg(100.4) and not TIERS[0].contains_avg(99.9)
    assert TIERS[1].contains_avg(99.5) and not TIERS[1].contains_avg(100.0)
    assert TIERS[2].contains_avg(98.0) and not TIERS[2].contains_avg(99.0)
