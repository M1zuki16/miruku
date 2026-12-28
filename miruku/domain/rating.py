"""单曲 Rating 的唯一实现：系数分档、向下取整、SSS+ 封顶、AP 加成。

保证：先乘、再 floor、最后加 AP 的 1。顺序不能换 —— 先加 1 再 floor，在 0.5 边界上差 1 分。
乘法全程用 `Decimal`：`13.7 × 21.6 × 1.003` 用 float 算是 296.99999…，落到 floor 就少 1 分。
公式与 14 个有名字的档位见 `docs/data.md §4.1`。KB §7.5 的站点对照表（9 种达成率 ×
定数 12.8–13.2，共 45 格）在 `tests/unit/test_rating.py` 里逐格复算。

不负责：不查库、不判断谱面收录、不按服务器挑定数（那在 `miruku/store/`）；不改判 AP 真假；
不选枠 —— 总 Rating 是 `b50.py` 的事。上层也不许再实现一遍，见 `docs/conventions.md §4.1`。

40% 以下另有 4 档没有评级名（4.8 / 3.2 / 1.6 / 0.0），`grade_for` 对它们返回空串。
历史锚点 13.7 / SSS / 100.3% = 296、13.0 / SSS+ / 100.5% = 292
（`tests/golden/40-rating-formula.yaml`）是早期人工采集值，只作回归对照。
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal

#: 达成率封顶 100.5%。超出部分官方不再多算，所以乘法之前先截断。
RATE_CAP = Decimal("1.005")

#: AP 加成的前提：达成率 ≥ 100%。低于 100% 在游戏里不可能是 AP / AP+。
#: 这是**官方规则**，不是取整也不是容差；放在 domain 而不是工具层，
#: 是为了让「这 1 分到底加不加」只有一个判断点（`docs/conventions.md §4.1`）。
AP_MIN_RATE = Decimal("1.000")

#: (评级名, 达成率下界（含）, 系数)，按达成率从高到低排列。
#: 顺序本身是有效信息：`grade_for` 取第一个 `rate >= 下界` 的档位，顺序写错会静默错档。
#: 名字为空串的 4 档在 40% 以下：30–40% → 4.8，20–30% → 3.2，10–20% → 1.6，<10% → 0.0
_BANDS: tuple[tuple[str, Decimal, Decimal], ...] = (
    ("SSS+", Decimal("1.005"), Decimal("22.4")),
    ("SSS", Decimal("1.000"), Decimal("21.6")),
    ("SS+", Decimal("0.995"), Decimal("21.1")),
    ("SS", Decimal("0.990"), Decimal("20.8")),
    ("S+", Decimal("0.980"), Decimal("20.3")),
    ("S", Decimal("0.970"), Decimal("20.0")),
    ("AAA", Decimal("0.940"), Decimal("16.8")),
    ("AA", Decimal("0.900"), Decimal("15.2")),
    ("A", Decimal("0.800"), Decimal("13.6")),
    ("BBB", Decimal("0.750"), Decimal("12.0")),
    ("BB", Decimal("0.700"), Decimal("11.2")),
    ("B", Decimal("0.600"), Decimal("9.6")),
    ("C", Decimal("0.500"), Decimal("8.0")),
    ("D", Decimal("0.400"), Decimal("6.4")),
    ("", Decimal("0.300"), Decimal("4.8")),
    ("", Decimal("0.200"), Decimal("3.2")),
    ("", Decimal("0.100"), Decimal("1.6")),
    ("", Decimal("0.000"), Decimal("0.0")),
)

#: 各档位的达成率上界（不含），只有反推用；最高档给 +∞。
#: 上界取「上一档的下界」，因为档位是左闭右开，反推得能判断目标落在本档内还是上一档。
#: 用 dict 而不是 list，是为了和 `_BANDS` 一样按下标取值，两边不会错位。
_UPPERS: dict[int, Decimal] = {}
for _i, (_name, _lower, _coef) in enumerate(_BANDS):
    _UPPERS[_i] = _BANDS[_i - 1][1] if _i > 0 else Decimal("Infinity")


def _to_decimal(value: float | int | str | Decimal) -> Decimal:
    """转成有限 `Decimal`；NaN / Infinity 一律拒绝。

    先 `str()` 再 `Decimal`：`Decimal(0.1)` 拿到的是 0.1000000000000000055511151231257827，
    `Decimal("0.1")` 才是用户写下的那个 0.1。
    NaN / Infinity 必须在入口挡住：`to_integral_value` 遇到它们抛 `InvalidOperation`，
    异常类名会漏到调用方，故障分类也会变成「内部错误」。
    """
    if isinstance(value, Decimal):
        return value
    try:
        dec = Decimal(str(value))
    except (ArithmeticError, ValueError) as exc:  # pragma: no cover - 防御性
        raise ValueError(f"无法解析为数值: {value!r}") from exc
    if not dec.is_finite():
        # NaN/Infinity 会让 `to_integral_value` 抛 InvalidOperation（异常类名会外泄）
        raise ValueError(f"数值必须是有限数: {value!r}")
    return dec


def achievement_from_percent(percent: float) -> float:
    """100.3 → 1.003。只在这里除以 100，不做任何取整。

    **如果**先把达成率四舍五入到整数百分比，99.49% 会变成 99% 掉进 SS 档（系数 20.8），
    而它本来就该走 SS+（21.1）——所以这一步只除不取整。
    """
    return float(_to_decimal(percent) / Decimal(100))


def grade_for(achievement: float | Decimal) -> tuple[str, Decimal]:
    """返回 (评级名, 评价系数)。40% 以下评级名为空串。

    下界含、上界不含。达成率为负直接抛错：负值不是「0 档」，是调用方算错了。
    """
    rate = _to_decimal(achievement)
    if rate < 0:
        raise ValueError(f"达成率不能为负: {achievement}")
    for name, lower, coef in _BANDS:
        if rate >= lower:
            return name, coef
    return "", Decimal("0.0")


@dataclass(frozen=True)
class RatingResult:
    """单曲 Rating 的完整推导过程。

    `base` 是 floor 之后的整数，`total = base + ap_bonus`。中间值全留着，
    是为了解释和单测能逐项对照 —— 只给一个总分的话，差 1 分时无从下手。
    """

    internal_level: float
    achievement: float
    grade: str
    coefficient: float
    effective_rate: float
    base: int
    ap_bonus: int
    total: int

    def formula(self) -> str:
        """把这次计算写成一行可核对的算式。"""
        return (
            f"floor({self.internal_level:g} × {self.coefficient:g} × {self.effective_rate:g})"
            f" = {self.base}"
            + (f"，AP +{self.ap_bonus}" if self.ap_bonus else "")
        )


def single_rating(internal_level: float, achievement: float, is_ap: bool = False) -> RatingResult:
    """单曲 Rating。

    定数 <= 0 或达成率为负抛 `ValueError`；达成率超过 100.5% 按 100.5% 计。
    返回的 `total` 已经是最终分数，调用方不要再加偏移。

    Args:
        internal_level: 定数，如 13.7
        achievement: 达成率的小数形式，如 1.003 表示 100.3%
        is_ap: 是否 AP（含 AP+）；是则 +1，与版本无关
    """
    lv = _to_decimal(internal_level)
    if lv <= 0:
        raise ValueError(f"定数必须为正: {internal_level}")
    rate = _to_decimal(achievement)
    if rate < 0:
        raise ValueError(f"达成率不能为负: {achievement}")

    grade, coef = grade_for(rate)
    # 分档看原始达成率，算分看截断后的达成率：100.8% 仍算 SSS+，但不多算分。
    eff = min(rate, RATE_CAP)
    raw = lv * coef * eff
    base = int(raw.to_integral_value(rounding=ROUND_FLOOR))
    bonus = 1 if is_ap else 0
    return RatingResult(
        internal_level=float(lv),
        achievement=float(rate),
        grade=grade,
        coefficient=float(coef),
        effective_rate=float(eff),
        base=base,
        ap_bonus=bonus,
        total=base + bonus,
    )


def single_rating_percent(internal_level: float, percent: float, is_ap: bool = False) -> RatingResult:
    """达成率用百分数表示的便捷入口（100.3 而非 1.003）。"""
    return single_rating(internal_level, achievement_from_percent(percent), is_ap=is_ap)


def ap_applies(achievement: float | Decimal, enabled: bool = True) -> bool:
    """这 1 分 AP 加成是否生效：达成率 ≥ 100%，且开关打开。

    `single_rating(..., is_ap=True)` 本身不判断达成率（公式只写「AP 时 +1」），
    判断放在这里，供工具层与回答层问同一句话。开关对应 `MIRUKU_RATING_AP_BONUS`
    （`docs/data.md §8`：国服 AP 是否 +1 待官方确认，当前默认开）。

    为什么门槛要在 domain：它改的是最终分数的加数，属于算分规则；
    放在工具层就意味着「换个入口就多 1 分」，这正是 `docs/conventions.md §4.1` 要防的事。
    """
    if not enabled:
        return False
    return _to_decimal(achievement) >= AP_MIN_RATE


@dataclass(frozen=True)
class RequiredRate:
    """反推结果。

    `rate` 向上取到 0.000001（即 0.0001%）：向下取会让 floor 少 1 分，宁可略高。
    """

    grade: str
    rate: Decimal  # 小数形式
    percent: float

    def text(self) -> str:
        return f"{self.percent:.4f}%（{self.grade or '—'}）"


def _floor_at(lv: Decimal, coef: Decimal, rate: Decimal) -> int:
    # 用 ROUND_FLOOR 而不是 int() 截断：int() 对负数往零方向走，是另一种取整。
    # 这里的入参已经校验为正，但仍然不靠输入范围来保证正确。
    return int((lv * coef * rate).to_integral_value(rounding=ROUND_FLOOR))


def required_achievement(
    internal_level: float, target_rating: int, is_ap: bool = False
) -> RequiredRate | None:
    """反推：要拿到至少 `target_rating`，至少要打到多少达成率。

    从低档往高档扫。系数是跳变的，所以不是每个目标分都能精确取到
    （定数 12.5：99.49% 得 258，99.5% 直接跳到 262，259–261 是空洞）。
    这时返回「首个达到或超过目标」的达成率，结果会略高于目标分 —— 这是设计行为，不是取整错误。
    返回 `None` 表示 SSS+ 打满也够不到，即定数太低，不是算错。
    `is_ap=True` 时先从目标里减掉那 1 分，因为那 1 分不来自达成率。
    """
    lv = _to_decimal(internal_level)
    if lv <= 0:
        raise ValueError(f"定数必须为正: {internal_level}")
    want = Decimal(int(target_rating)) - (Decimal(1) if is_ap else Decimal(0))
    if want <= 0:
        # 目标已经拿满：任何达成率都达标，给 0 而不是负数。
        return RequiredRate(grade="", rate=Decimal("0"), percent=0.0)

    for idx in range(len(_BANDS) - 1, -1, -1):
        name, lower, coef = _BANDS[idx]
        if coef <= 0:
            continue
        upper = _UPPERS[idx]  # 该档上界（不含）；最高档为 +∞
        # 最高档（SSS+）：达成率封顶 1.005，值固定
        if lower >= RATE_CAP:
            if _floor_at(lv, coef, RATE_CAP) >= want:
                return RequiredRate(grade=name, rate=RATE_CAP, percent=100.5)
            continue

        hi_eff = min(upper, RATE_CAP)
        # 打到本档下界就够了：直接返回下界，不必解方程。
        if _floor_at(lv, coef, lower) >= want:
            return RequiredRate(grade=name, rate=lower, percent=float(lower * 100))

        r = want / (lv * coef)
        # 只接受落在 [下界, 有效上界) 内的解，其余档位跳过。
        if not (lower <= r < hi_eff):
            continue
        # 向上取到 0.000001，并回验 floor 达标；宁可多 0.0001% 也不能少 1 分。
        # 后面 8 步是防御上界 —— 正常情况下第一次就已经判定。
        cand = r.quantize(Decimal("0.000001"), rounding="ROUND_CEILING")
        for _ in range(8):
            if cand < hi_eff and _floor_at(lv, coef, cand) >= want:
                return RequiredRate(grade=name, rate=cand, percent=float(cand * 100))
            cand += Decimal("0.000001")
    return None


def summarize_ratings(levels_and_rates: Iterable[tuple[float, float]]) -> int:
    """一组 (定数, 达成率) 的单曲 Rating 之和；空输入得 0。

    逐张相加，不做选枠 —— 需要 B15/B35 时用 `b50.total_rating`。
    """
    return sum(single_rating(lv, rate).total for lv, rate in levels_and_rates)
