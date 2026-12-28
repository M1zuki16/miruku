"""单曲 Rating 的独立复算：用另一套写法算一遍，和 `miruku/domain/rating.py` 对格子。

和 `test_rating.py` 的分工：那边钉的是**已知锚点**（KB 站点表 45 格、历史值 296/292），
会随实现一起改；这里刻意**不 import 被测的表**，系数与档位在本文件里按 `docs/data.md §4.1`
重写一遍，两边同时改错才会一起过。覆盖 7 个定数 × 21 个达成率 × AP 两态 = 294 格。

不测什么：不测反推的搜索策略、不测取整边界以外的行为（那些在 `test_rating.py`）。
"""

from __future__ import annotations

import pytest

from miruku.domain.rating import (
    grade_for,
    required_achievement,
    single_rating,
)

#: `docs/data.md §4.1.1` 的系数表 + 40% 以下四档，按达成率下界从高到低。
#: 这里是**另一份**字面量，不复用 `miruku.domain.rating._BANDS`：复用就失去了交叉验证的意义。
BANDS: tuple[tuple[str, str, str], ...] = (
    ("1.005", "SSS+", "22.4"),
    ("1.000", "SSS", "21.6"),
    ("0.995", "SS+", "21.1"),
    ("0.990", "SS", "20.8"),
    ("0.980", "S+", "20.3"),
    ("0.970", "S", "20.0"),
    ("0.940", "AAA", "16.8"),
    ("0.900", "AA", "15.2"),
    ("0.800", "A", "13.6"),
    ("0.750", "BBB", "12.0"),
    ("0.700", "BB", "11.2"),
    ("0.600", "B", "9.6"),
    ("0.500", "C", "8.0"),
    ("0.400", "D", "6.4"),
    ("0.300", "", "4.8"),
    ("0.200", "", "3.2"),
    ("0.100", "", "1.6"),
    ("0.000", "", "0.0"),
)

RATE_CAP = "1.005"


def _expected(internal_level: float, rate: float, is_ap: bool = False) -> tuple[int, str]:
    """按定义算一遍：floor(定数 × 系数 × min(达成率, 100.5%)) + AP。

    用 `Fraction` 而不是 `Decimal`，是第二套数值实现：两边都落到同一个整数才算对。
    """
    from fractions import Fraction

    r = Fraction(str(rate))
    coef = Fraction(next(c for lower, _, c in BANDS if r >= Fraction(lower)))
    lv = Fraction(str(internal_level))
    effective = min(r, Fraction(RATE_CAP))
    base = int(lv * coef * effective)  # int() 对正数就是向下取整
    grade = next(name for lower, name, _ in BANDS if r >= Fraction(lower))
    return base + (1 if is_ap else 0), grade


LEVELS = [13.7, 13.0, 12.8, 14.7, 15.0, 9.6, 11.2]
RATES = [1.005, 1.0049, 1.0, 0.9999, 0.995, 0.99, 0.98, 0.97, 0.94, 0.9,
         0.8, 0.75, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0, 0.999]


@pytest.mark.parametrize("internal_level", LEVELS)
def test_rating_matches_independent_recompute(internal_level: float) -> None:
    """294 格逐一核对：每个定数 × 21 达成率 × AP 两态，结果与独立实现相同。"""
    for rate in RATES:
        for is_ap in (False, True):
            want_total, want_grade = _expected(internal_level, rate, is_ap)
            got = single_rating(internal_level, rate, is_ap=is_ap)
            assert got.total == want_total, f"定数 {internal_level} / {rate} / AP={is_ap}"
            assert grade_for(rate)[0] == want_grade, f"档位不符：{rate}"


def test_required_achievement_result_really_reaches_target() -> None:
    """反推出来的达成率回代必须真的达标——「宁可多 0.0001% 也不能少 1 分」。"""
    for internal_level in (12.5, 13.0, 13.7, 14.0):
        for target in range(200, 340, 7):
            req = required_achievement(internal_level, target)
            if req is None:
                # 说不可达就必须真的不可达：101.0% 都够不到
                assert single_rating(internal_level, 1.005).total < target, (
                    f"定数 {internal_level} 目标 {target}：判为不可达，但 100.5% 其实够"
                )
                continue
            assert single_rating(internal_level, float(req.rate)).total >= target, (
                f"定数 {internal_level} 目标 {target}：返 {req.rate} 但回代不够"
            )
