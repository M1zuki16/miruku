"""水鱼成绩快照 → B50 拆分（纯函数，不碰 IO）。

保证：只做筛选与排序，不重算单曲 Rating —— `ra` 是接口直接给出的值，本模块原样使用。
排序键 `(-ra, 曲名)` 在 `ra` 相同时按曲名定序，结果不随 records 的返回顺序变化。

不负责：不判断当前版本。水鱼用 `music_data.basic_info.is_new` 直接标新曲，
本地 KB 用「谱面版本」（`b50.py`，见 `docs/data.md §4.3`）—— 两套归类依据，别互换，
换错了 B15 的归属会变而分数看上去仍然合理。也不查库、不联网、不写库。

规则：
- B15 = 标了 `is_new` 的谱面里 `ra` 前 15；
- B35 = 其余里 `ra` 前 35；
- B25 是 Splash 之前的老规则，本项目不用。
来源：官方 API 文档 §3.1.7（「新版本 … 15 张，旧版本 … 35(25) 张」）
      https://maimai.diving-fish.com/manual/docs/developer/zh-api-document
总 Rating = B15 + B35。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

B15_SLOTS = 15
B35_SLOTS = 35


@dataclass(frozen=True)
class B50Row:
    """一行 B50 明细。

    字段名沿用接口原名（`ra` / `achievements`），方便和原始 JSON 直接对照，
    不用在两套命名之间来回换。
    """

    song_id: int
    title: str
    type: str
    level_index: int
    level: str
    level_label: str
    achievements: float
    ra: int
    is_new: bool
    version: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def split_b50(
    records: Sequence[Mapping[str, Any]],
    music_lookup: Mapping[tuple[int, str], Mapping[str, Any]],
    *,
    b15_slots: int = B15_SLOTS,
    b35_slots: int = B35_SLOTS,
) -> dict[str, Any]:
    """拆出 B15 / B35 两份明细并求和。

    `records` 是水鱼 `/player/records` 的 records；
    `music_lookup[(song_id, type)]` 提供 `{is_new, version, title}`。

    跳过的三种记录（返回值里都不出现，`record_count` 也不计）：
    `song_id` 不是数字、`type` 为空、`ra` 为 None。
    最后一条尤其重要：`ra` 缺失不等于 0 分，把它当 0 会多出一行永远不会进榜的垃圾数据。
    缺 `music_lookup` 时该行 `is_new` 为 False，会被算进 B35 —— 这是已知降级，不是错误。
    池子不足槽位数时返回实际张数，不补空位。
    """
    rows: list[B50Row] = []
    for r in records:
        try:
            sid = int(r.get("song_id"))
            typ = str(r.get("type") or "")
        except (TypeError, ValueError):
            continue
        if not typ:
            continue
        meta = music_lookup.get((sid, typ)) or {}
        ra = r.get("ra")
        if ra is None:
            continue
        rows.append(
            B50Row(
                song_id=sid,
                title=str(r.get("title") or meta.get("title") or ""),
                type=typ,
                level_index=int(r.get("level_index") or 0),
                level=str(r.get("level") or ""),
                level_label=str(r.get("level_label") or ""),
                achievements=float(r.get("achievements") or 0.0),
                ra=int(ra),
                is_new=bool(meta.get("is_new")),
                version=str(meta.get("version") or ""),
            )
        )

    def top(items: list[B50Row], n: int) -> list[B50Row]:
        # 只排到曲名：`ra` 与曲名都相同的两行靠 `sorted` 的稳定性保持输入顺序。
        return sorted(items, key=lambda x: (-x.ra, x.title))[:n]

    b15 = top([r for r in rows if r.is_new], b15_slots)
    b35 = top([r for r in rows if not r.is_new], b35_slots)
    return {
        "rating_total": sum(r.ra for r in b15) + sum(r.ra for r in b35),
        "b15": [r.as_dict() for r in b15],
        "b35": [r.as_dict() for r in b35],
        "b15_sum": sum(r.ra for r in b15),
        "b35_sum": sum(r.ra for r in b35),
        "b15_count": len(b15),
        "b35_count": len(b35),
        "record_count": len(rows),
        "policy": "B15=is_new 前 15；B35=其余前 35；总=两者和（水鱼 is_new 口径，与本地 KB 版本口径分开）",
    }
