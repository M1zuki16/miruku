"""领域模型（纯数据，无行为副作用）。

保证：全部是 `frozen=True` 的 dataclass，构造后不可变 —— 传进 Rating / B50 / 容差这些
纯函数时不必担心被改。字段名按 `docs/data.md §1.1` 的术语分家：`internal_level` 是定数
（14.7），`level` 是标称档位（14+），混用会直接算错分。

不负责：不校验、不解析、不补默认值。源数据缺字段就如实留 `None` 或空串，
由调用方决定降级路径；本模块不含任何 IO、排序或计算。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Sheet:
    """一张谱面。字段对应 dxdata 的 sheets[]。"""

    id: str
    song_id: str
    title: str
    type: str  # std / dx
    difficulty: str  # basic / advanced / expert / master / remaster
    level: str  # 标称等级，如 "13+"
    internal_level: float  # 定数 internalLevelValue
    # 物量 noteCounts.total。None = 源数据缺失，禁止折成 0：
    # 0 会让容差表算出除零后的一串 0，看着像「这张谱面没有容错」，其实是数据没抓到。
    note_count: int | None
    version: str  # 谱面版本（B15/B35 归类依据，不是乐曲版本）
    release_date: str  # YYYY-MM-DD
    # 收录；空 = 全服下架。「少了 cn 但非空」是国服未收录，两种状态不能合并，见 docs/data.md §4.6
    server_ids: tuple[str, ...] = ()
    is_special: bool = False  # 宴谱
    note_designer: str = "-"

    @property
    def is_delisted(self) -> bool:
        """整格 `-` 才是全服下架。

        国服未收录是「收录串非空但不含 cn」，在这里必须返回 False ——
        把两者写成同一种状态，会让下架曲出现在国服推荐里。
        """
        return len(self.server_ids) == 0

    @property
    def playable_cn(self) -> bool:
        """国服可玩：收录串里含 `cn`。"""
        return "cn" in self.server_ids

    @property
    def server_text(self) -> str:
        """收录列原样输出：`jp;intl;usa;cn`，下架为 `-`。"""
        return ";".join(self.server_ids) if self.server_ids else "-"


@dataclass(frozen=True)
class Song:
    """一首曲及其全部谱面。

    `version` 是乐曲首版版本，不是谱面版本；B15/B35 归类看的是 `Sheet.version`。
    """

    id: str
    title: str
    artist: str
    version: str  # 乐曲首版版本（≠ 谱面版本）
    category: str = ""
    bpm: float = 0.0
    aliases: tuple[str, ...] = ()
    sheets: tuple[Sheet, ...] = ()


@dataclass(frozen=True)
class VersionInfo:
    """版本表的一行。

    `release_date` 固定 `YYYY-MM-DD`：定长且左补零，字典序就是日期序，
    所以 `b50.current_version` 直接比字符串、不解析日期。
    """

    version: str
    abbr: str
    release_date: str  # YYYY-MM-DD


@dataclass(frozen=True)
class ScoreEntry:
    """一条成绩（v1 不联网查分；仅用于纯函数计算与解释）。

    `achievement` 用小数形式（0.9876 而不是 98.76），与 `rating.single_rating` 的入参一致；
    `sheet_version` 是谱面版本，B15/B35 按它归类。
    """

    sheet_id: str
    title: str
    sheet_version: str  # 谱面版本
    internal_level: float
    achievement: float  # 小数形式：0.9876
    is_ap: bool = False
    difficulty: str = ""
    type: str = ""


@dataclass(frozen=True)
class AliasEntry:
    """一首曲的别名集合，供 `alias.AliasIndex` 建索引。"""

    song_id: str
    title: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
