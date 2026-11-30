"""分数线（容错表）与物量：从站点 `/tolerance` 页 JS 提取的纯函数。

保证：给定物量与目标达成率，算出逐类型的 great / good / miss 允许量与绝赞允许量，
结果与站点一致，公式版本见 `FORMULA_VERSION`。
所有允许量都过 `min(count, ...)`：算出来的是「最多能错多少」，不可能超过该类型物量本身。
99% 档的 HOLD / TOUCH 就会撞到这个截断，省掉 `min` 会算出不存在的数值。
`floorLoss` 里的 `+1e-9` 是给浮点除法兜底：`allowed_loss / x` 数学上正好是整数时，
浮点可能落成 3.9999999…，没有这个尾巴会少允许一个错。

不负责：不查库、不判断收录；`noteCounts` 缺 `total` 时返回 `None` 而不是 0 ——
「物量未知」和「物量为 0」是两回事，既不能写 0，也不能据此生成分数线。
达成率与 Rating 的换算不在本模块，见 `rating.py` 与 `docs/data.md §4.1`。

权重：tap=500, hold=1000, slide=1500, touch=500, break=2500
    W = tap*500 + hold*1000 + slide*1500 + touch*500 + break*2500
    allowed_loss = max(0, 101 - target)
    base = 100 / W
    tapGreatLoss = 100 * base; tapGoodLoss = 250 * base; tapMissLoss = 500 * base
    break50Loss = 0.25 / break; break100Loss = 0.5 / break
    floorLoss(x) = floor(allowed_loss / x + 1e-9)
    mult = {tap: 1, hold: 2, slide: 3, touch: 1}
    type.great = min(type.count, floorLoss(tapGreatLoss * mult[type]))  # good / miss 同理
    maxBreak50 = min(break, floorLoss(break50Loss)); maxBreak100 同理
    break50PerTapGreat = tapGreatLoss / break50Loss

样本（系ぎて DX MASTER，862/59/73/118/88，total 1200）：
    100.5 → TAP 43/17/8, HOLD 21/8/4, SLIDE 14/5/2, TOUCH 43/17/8，绝赞 88/88，比值 4.01
    99    → TAP 175/70/35, HOLD 59/35/17, SLIDE 58/23/11, TOUCH 118/70/35
    （99 档 HOLD/TOUCH 被 min(count, ...) 截断，所以不能省掉 min）
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

#: 页面「常用目标」六档（入库至少覆盖这六档）
TARGET_RATES: tuple[float, ...] = (97.0, 98.0, 99.0, 99.5, 100.0, 100.5)

#: 站点公式版本号（站点 v1.7.193 采样日）。
#: 改动下面的权重或多重倍率就等于换了公式，这个字符串必须同步改，否则对不上是哪个版本算的。
FORMULA_VERSION = "dxrating-1.7.193-2026-12-03"

NOTE_WEIGHTS: dict[str, int] = {"tap": 500, "hold": 1000, "slide": 1500, "touch": 500, "break": 2500}
TYPE_MULT: dict[str, int] = {"tap": 1, "hold": 2, "slide": 3, "touch": 1}

_GOOD_FACTOR = 250
_MISS_FACTOR = 500
_BREAK50_FACTOR = 0.25
_BREAK100_FACTOR = 0.5
_EPS = 1e-9


def normalize_note_counts(note_counts: Mapping[str, Any] | None) -> dict[str, int] | None:
    """把 API 的 `noteCounts` 归一化成 int 六元组；`total` 缺失返回 None。

    `touch` 缺失按 0 处理（STD 谱面没有 TOUCH，不是"未知"）；其余字段缺失同样按 0，
    但只有 `total` 缺失才代表"物量不可用"。
    """
    if not isinstance(note_counts, Mapping):
        return None
    total = note_counts.get("total")
    if total is None:
        return None
    return {
        "tap": int(note_counts.get("tap") or 0),
        "hold": int(note_counts.get("hold") or 0),
        "slide": int(note_counts.get("slide") or 0),
        "touch": int(note_counts.get("touch") or 0),
        "break": int(note_counts.get("break") or 0),
        "total": int(total),
    }


def sum_mismatch(nc: Mapping[str, int]) -> bool:
    """物量分解之和是否与 `total` 不等（基线应为 0 例）。

    单独留一个判断，是因为源数据确实会出这种事。发现不等时不能静默按 `total` 算 ——
    那样分母和权重都错了，容差表会整行失真，而表面上看不出异常。
    """
    return nc["tap"] + nc["hold"] + nc["slide"] + nc["touch"] + nc["break"] != nc["total"]


def _floor_loss(unit_loss: float, allowed_loss: float) -> int:
    # 加 EPS 再 floor：数学上除尽的除法，浮点可能算出 3.9999999…，少给一个错。
    return math.floor(allowed_loss / unit_loss + _EPS)


def compute_tolerance(note_counts: Mapping[str, Any] | None, target_rate: float) -> dict[str, Any] | None:
    """单张谱面 × 单档目标的容错行；物量不可用返回 None。

    `target_rate` 用百分数（100.3 而不是 1.003）。两种写法容易混，本模块内部全程用百分数，
    不转小数 —— 转一次就多一个差 100 倍的机会。
    物量权重为 0（全是 0 物量的坏数据）或目标超过 101% 时返回 None：这两种情况都没有可算的容差。
    """
    nc = normalize_note_counts(note_counts)
    if nc is None:
        return None
    weight = sum(nc[key] * NOTE_WEIGHTS[key] for key in NOTE_WEIGHTS)
    if weight <= 0 or target_rate > 101:
        return None

    allowed_loss = max(0.0, 101.0 - float(target_rate))
    base = 100.0 / weight
    tap_great_loss = 100 * base
    tap_good_loss = _GOOD_FACTOR * base
    tap_miss_loss = _MISS_FACTOR * base
    brk = nc["break"]
    # 无 BREAK 的谱面：绝赞允许量恒为 0、比值恒为 0.0，用 0.0 而不是 None 让下游直接格式化。
    break50_loss = _BREAK50_FACTOR / brk if brk else 0.0
    break100_loss = _BREAK100_FACTOR / brk if brk else 0.0

    row: dict[str, Any] = {"target_rate": float(target_rate), "allowed_loss": allowed_loss}
    for kind, mult in TYPE_MULT.items():
        count = nc[kind]
        row[f"{kind}_great"] = min(count, _floor_loss(tap_great_loss * mult, allowed_loss))
        row[f"{kind}_good"] = min(count, _floor_loss(tap_good_loss * mult, allowed_loss))
        row[f"{kind}_miss"] = min(count, _floor_loss(tap_miss_loss * mult, allowed_loss))

    row["max_break50"] = min(brk, _floor_loss(break50_loss, allowed_loss)) if brk else 0
    row["max_break100"] = min(brk, _floor_loss(break100_loss, allowed_loss)) if brk else 0
    row["break50_per_tap_great"] = round(tap_great_loss / break50_loss, 4) if brk else 0.0
    return row


def is_feasible(target_rate: float) -> bool:
    """目标达成率是否在可算范围内：开区间 (0, 101]。

    0 没意义（不需要容差表），超过 101 就是站点公式之外，直接判不可用而不是硬算。
    """
    return 0 < float(target_rate) <= 101
