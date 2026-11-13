"""达标线必须可达且最小：`G≥X` 要真能达标，X−0.1 必须不达标。

这组用例钉住 2026-12-06 的矛盾：正文写 SSS+≥13.3，却推荐了连 SSS+ 都到不了平均线的 13.2。
"""

from __future__ import annotations

from math import ceil, floor

import pytest

from miruku.domain.practice import (
    _COEF,
    build_practice_plan,
    ceil1,
    level_cap_for_rating,
)

GRADES = tuple(_COEF)


def _rating(level: float, grade: str) -> int:
    """按定数与评级算单曲 Rating，留一点误差余量。"""
    coef, rate = _COEF[grade]
    return floor(level * coef * rate + 1e-9)


@pytest.mark.parametrize("rating,target", [
    (4000, 4500), (7000, 7500), (8000, 8500), (9000, 9500), (10000, 10500),
    (12000, 13000), (13500, 14500), (14000, 15000), (14690, 15690), (15000, 16000),
])
def test_need_is_minimal_and_reachable(rating: int, target: int) -> None:
    """每档达标线都能真的达标，且减 0.1 就不达标。"""
    plan = build_practice_plan(rating, target, level_cap=level_cap_for_rating(rating))
    target_line = ceil(target / 50)
    for grade in GRADES:
        need = plan.need_sssp if grade == "SSS+" else (plan.need_sss if grade == "SSS" else None)
        if need is None:
            continue
        assert _rating(need, grade) >= target_line, f"{grade}≥{need} 到不了平均线 {target_line}"
        assert _rating(round(need - 0.1, 1), grade) < target_line, f"{grade}≥{need} 不是最小可行值"


def test_need_floor_is_sssp_line_not_margin() -> None:
    """推荐下限就是 SSS+ 达标线，不再多留 0.3 缓冲：13.326 向上取 13.4。"""
    plan = build_practice_plan(14000, 15000, level_cap=14.3)
    assert plan.need_sssp == 13.4            # 300 / (22.4×1.005) = 13.326 → 向上取 13.4
    assert plan.low == plan.need_sssp        # 下限 = SSS+ 达标线
    assert plan.high == 14.3                 # 上限 = 可打上限
    assert "再低就连 SSS+ 都到不了平均线" in plan.plan_text
    assert "13.3" not in plan.plan_text.split("推荐条件")[1].split("\n")[0]


def test_ceil1_semantics() -> None:
    """向上取整到一位：13.326 得 13.4，整数不被改动。"""
    assert ceil1(13.3262) == 13.4
    assert ceil1(13.0) == 13.0
    assert ceil1(6.6628) == 6.7
    assert ceil1(150 / 21.6) == 7.0          # 6.944 → 7.0（向下取 6.9 只有 149 分）
