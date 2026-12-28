"""单曲 Rating：系数表、floor 顺序、100.5% 封顶、AP 加成与反推达成率。

交叉验证三源：KB 的 9×5 站点对照表（45 格）、原 bot 实测 G29=296 / G30=292、
以及反推往返。公式见 `docs/data.md §4.1`。
"""

from __future__ import annotations

import pytest

from miruku.domain.rating import (
    achievement_from_percent,
    ap_applies,
    grade_for,
    required_achievement,
    single_rating,
    single_rating_percent,
)

# KB §7.5：定数 12.8–13.2 × 达成率 100.5/100/99.5/99/98/97/94/90/80
REFERENCE_TABLE = [
    # (达成率%, [12.8, 12.9, 13.0, 13.1, 13.2])
    (100.5, [288, 290, 292, 294, 297]),
    (100.0, [276, 278, 280, 282, 285]),
    (99.5, [268, 270, 272, 275, 277]),
    (99.0, [263, 265, 267, 269, 271]),
    (98.0, [254, 256, 258, 260, 262]),
    (97.0, [248, 250, 252, 254, 256]),
    (94.0, [202, 203, 205, 206, 208]),
    (90.0, [175, 176, 177, 179, 180]),
    (80.0, [139, 140, 141, 142, 143]),
]
LEVELS = [12.8, 12.9, 13.0, 13.1, 13.2]


@pytest.mark.parametrize("percent,expected", REFERENCE_TABLE)
def test_reference_table(percent: float, expected: list[int]) -> None:
    """站点对照表 45 格逐格相等。"""
    got = [single_rating_percent(lv, percent).total for lv in LEVELS]
    assert got == expected, f"{percent}% -> {got} != {expected}"


def test_g29_sss_100_3() -> None:
    """G29：13.7 / SSS / 100.3% → 296。算成 295 说明是先加 AP 再 floor。"""
    r = single_rating_percent(13.7, 100.3)
    assert r.grade == "SSS"
    assert r.base == 296
    assert r.total == 296


def test_g30_sss_plus_100_5() -> None:
    """G30：13.0 / SSS+ / 100.5% → 292。"""
    r = single_rating_percent(13.0, 100.5)
    assert r.grade == "SSS+"
    assert r.total == 292


def test_ap_bonus_plus_one() -> None:
    """AP 只加 1 分，且加在 floor 之后。"""
    plain = single_rating_percent(13.7, 100.3)
    ap = single_rating_percent(13.7, 100.3, is_ap=True)
    assert ap.total == plain.total + 1 == 297


def test_rate_cap_at_100_5() -> None:
    """103% 与 100.5% 同分（封顶），但等级仍按 SSS+ 记。"""
    a = single_rating_percent(13.0, 100.5)
    b = single_rating_percent(13.0, 103.0)
    assert a.total == b.total
    assert b.effective_rate == pytest.approx(1.005)


@pytest.mark.parametrize(
    "percent,grade",
    [
        (100.5, "SSS+"), (100.4, "SSS"), (100.0, "SSS"), (99.99, "SS+"),
        (99.5, "SS+"), (99.49, "SS"), (99.0, "SS"), (98.99, "S+"),
        (98.0, "S+"), (97.99, "S"), (97.0, "S"), (96.99, "AAA"),
        (94.0, "AAA"), (93.99, "AA"), (90.0, "AA"), (89.99, "A"),
        (80.0, "A"), (79.99, "BBB"), (75.0, "BBB"), (74.99, "BB"),
        (70.0, "BB"), (69.99, "B"), (60.0, "B"), (59.99, "C"),
        (50.0, "C"), (49.99, "D"), (40.0, "D"), (39.99, ""),
    ],
)
def test_grade_boundaries(percent: float, grade: str) -> None:
    """系数只在边界跳变，边界值归高档。"""
    assert grade_for(achievement_from_percent(percent))[0] == grade


@pytest.mark.parametrize(
    "percent,coef",
    [(39.9, 4.8), (29.9, 3.2), (19.9, 1.6), (9.9, 0.0), (0.0, 0.0)],
)
def test_below_d_coefficients(percent: float, coef: float) -> None:
    """B 以下四档没有评级名，系数仍在表里。"""
    assert float(grade_for(achievement_from_percent(percent))[1]) == coef


def test_required_achievement_roundtrip() -> None:
    """反推→正算往返：给出的达成率至少拿到目标分，减一丁点就不够。

    系数跳变让某些目标分不可达（定数 12.5 在 99.49%→258、99.5%→262，中间没有 259–261），
    所以返回「首个 ≥ 目标」，允许略超。
    """
    for lv, target in [(13.7, 296), (13.0, 292), (12.5, 260), (14.0, 300), (14.9, 320)]:
        req = required_achievement(lv, target)
        assert req is not None, f"{lv}/{target} 反推失败"
        got = single_rating(lv, float(req.rate)).total
        assert got >= target, f"{lv}/{target} 反推不足：{got}"
        # 再低 0.000001 就必须拿不到
        assert single_rating(lv, float(req.rate) - 0.000001).total < target


def test_required_achievement_with_ap() -> None:
    """带 AP 反推要把那 1 分算进去，否则会要求过高达成率。"""
    req = required_achievement(13.7, 296, is_ap=True)
    assert req is not None
    assert single_rating(13.7, float(req.rate), is_ap=True).total == 296


def test_required_achievement_unreachable() -> None:
    """定数太低时 SSS+ 也到不了，返回 None 由上层说明「定数太低」。"""
    assert required_achievement(1.0, 300) is None


def test_invalid_inputs() -> None:
    """非法定数与达成率抛 ValueError，不做静默钳制。"""
    with pytest.raises(ValueError):
        single_rating(0, 1.0)
    with pytest.raises(ValueError):
        single_rating(13.0, -0.1)


def test_ap_applies_requires_full_combo() -> None:
    """AP 那 1 分的门槛在 domain：达成率 >= 100% 才给，99.9999% 不给。"""
    assert ap_applies(1.005) is True
    assert ap_applies(1.000) is True
    assert ap_applies(0.999999) is False
    assert ap_applies(0.98) is False


def test_ap_applies_honours_config_switch() -> None:
    """`MIRUKU_RATING_AP_BONUS=0` 时即使达成率满也不给这 1 分。"""
    assert ap_applies(1.005, enabled=False) is False
    assert ap_applies(1.005, enabled=True) is True