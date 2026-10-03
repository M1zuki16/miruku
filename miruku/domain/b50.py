"""总 Rating（B50）：新曲枠取 15 张、其余取 35 张，两者求和。

保证：同一组成绩的结果不随输入顺序变化。排序键 `(-单曲 Rating, -定数, 曲名, 谱面 id)`
在分数与定数都相同时仍能定序 —— 只按分数排，同分谱面的先后就取决于 SQLite 的返回顺序，
同一份数据跑两次可能给出不同的榜单。
归类看**谱面自身**的上线版本，不看乐曲首发版本；后期追加的 Re:MASTER 算追加那一版。
定义见 `docs/data.md §4.3`，理论上限见 `docs/data.md §4.5`。

不负责：不读库、不读配置。版本表与 `MIRUKU_RATING_B15_INCLUDE_PREVIOUS` 的取值
由调用方（`miruku/agent/tools/rating.py`）转成 `versions` / `b15_versions` 传进来。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .models import ScoreEntry, VersionInfo
from .rating import single_rating

B15_SIZE = 15
B35_SIZE = 35
B50_SIZE = B15_SIZE + B35_SIZE


def current_version(versions: Sequence[VersionInfo]) -> str:
    """当前版本 = `release_date` 最大的那个版本。

    只做字符串比较：`YYYY-MM-DD` 定长且左补零，字典序与日期序一致，不必解析成日期。
    同名次不唯一（同日上线多个版本）时抛错，不随手挑一个 —— 挑错会让 B15 的归属悄悄变掉。
    `versions` 为空也抛错：没有版本表就无从判定，返回空串只会把问题推到下游。
    """
    if not versions:
        raise ValueError("versions 为空，无法判定当前版本")
    latest = max(versions, key=lambda v: v.release_date)
    ties = [v.version for v in versions if v.release_date == latest.release_date]
    if len(ties) > 1:
        raise ValueError(f"当前版本判定不唯一（同日上线多个版本）: {ties}")
    return latest.version


def entry_rating(entry: ScoreEntry) -> int:
    """单条成绩的单曲 Rating（含 AP +1）。

    每次都重算，不缓存：一张榜单只算几十次乘法，缓存要另外维护失效，
    省下的时间不值这个风险。定数与达成率的来源由调用方负责。
    """
    return single_rating(entry.internal_level, entry.achievement, entry.is_ap).total


def _sorted_desc(entries: Iterable[ScoreEntry]) -> list[ScoreEntry]:
    # 同分时先比定数（定数高的更难打，同一分更值钱），再比曲名与谱面 id。
    # 末尾的 sheet_id 是兜底：同名曲、同定数、同分的两张谱面才算真并列，也要有确定顺序。
    return sorted(
        entries,
        key=lambda e: (-entry_rating(e), -e.internal_level, e.title, e.sheet_id),
    )


@dataclass(frozen=True)
class B50Split:
    """一次选枠的结果。`b15_pool` / `b35_pool` 是候选池大小，不是落选张数。"""

    current_version: str
    b15: tuple[ScoreEntry, ...]
    b35: tuple[ScoreEntry, ...]
    b15_pool: int  # 进入新曲枠候选的谱面数
    b35_pool: int  # 进入旧曲枠候选的谱面数

    @property
    def total(self) -> int:
        return sum(entry_rating(e) for e in self.b15) + sum(entry_rating(e) for e in self.b35)

    @property
    def average(self) -> float:
        n = len(self.b15) + len(self.b35)
        return self.total / n if n else 0.0

    def missing_slots(self) -> int:
        """距离 50 张还差几张；打满为 0，不足 50 张时为正数。"""
        return B50_SIZE - (len(self.b15) + len(self.b35))


def split_b50(
    entries: Iterable[ScoreEntry],
    current: str,
    *,
    size_b15: int = B15_SIZE,
    size_b35: int = B35_SIZE,
    b15_versions: set[str] | None = None,
) -> B50Split:
    """按谱面版本把成绩拆进 B15 / B35，各取前 N 张。

    池子不足 N 张时返回全部，不补位也不报错，差额看 `missing_slots()`。
    `b15_versions` 给 None 或空集合都只算当前版本；`current` 无论如何都并进候选集合，
    否则传错集合会让当前版本的谱面全部掉进 B35，而结果看上去只是「分低了一点」。
    """
    allowed = set(b15_versions) if b15_versions else {current}
    allowed.add(current)
    pool15: list[ScoreEntry] = []
    pool35: list[ScoreEntry] = []
    for e in entries:
        (pool15 if e.sheet_version in allowed else pool35).append(e)
    return B50Split(
        current_version=current,
        b15=tuple(_sorted_desc(pool15)[:size_b15]),
        b35=tuple(_sorted_desc(pool35)[:size_b35]),
        b15_pool=len(pool15),
        b35_pool=len(pool35),
    )


def total_rating(entries: Iterable[ScoreEntry], current: str) -> int:
    """总 Rating = B15 + B35 的和；空输入得 0。"""
    return split_b50(entries, current).total


def previous_versions(versions: Sequence[VersionInfo], current: str, n: int = 1) -> list[str]:
    """当前版本之前的至多 `n` 个版本，按上线日升序。

    `n` 超过已存在的版本数时只返回现有的，不补空位。
    版本表里找不到 `current` 时抛错 —— 返回空列表会让新曲枠悄悄退化成只算当前版本。
    """
    ordered = [v.version for v in sorted(versions, key=lambda x: x.release_date)]
    if current not in ordered:
        raise ValueError(f"当前版本 {current!r} 不在版本表中")
    idx = ordered.index(current)
    return ordered[max(0, idx - n): idx]


def b15_version_set(current: str, previous: Sequence[str] | None = None) -> set[str]:
    """B15 候选版本集合：默认只有当前版本，再并上调用方给的前几个版本。

    用集合是因为查的是成员关系；调用方给重复版本也不会让候选被算两次。
    """
    return {current, *(previous or [])}


def theoretical_max(
    sheets: Iterable[tuple[float, str]],
    current_version: str,
    *,
    ap: bool = True,
    b15_versions: set[str] | None = None,
) -> int:
    """理论最高 B50：所有谱面按 100.5% 打满，`ap=True` 时再加 AP 的 1 分。

    必须由数据算出来。常见错误是 `50 × 最高单曲 Rating`（如 50 × 338 = 16900），
    它假设新曲枠池子足够深；池子不够时这个式子会明显高估。见 `docs/data.md §4.5`。
    100.5% 的截断在这里是字面量：本函数不经过 `rating.RATE_CAP`，
    所以改封顶值时两处都要看。

    Args:
        sheets: (定数, 谱面版本) 的序列
        current_version: 当前版本名
        b15_versions: B15 候选版本集合；默认只有 `current_version`（不含上一版本）。
            官方若把规则改成含上一版本，由调用方传入更大的集合即可，公式不用动。
    """
    allowed = set(b15_versions) if b15_versions else {current_version}
    allowed.add(current_version)
    b15_pool: list[int] = []
    b35_pool: list[int] = []
    for level, version in sheets:
        value = single_rating(level, 1.005, is_ap=ap).total
        (b15_pool if version in allowed else b35_pool).append(value)
    b15_pool.sort(reverse=True)
    b35_pool.sort(reverse=True)
    return sum(b15_pool[:B15_SIZE]) + sum(b35_pool[:B35_SIZE])


@dataclass(frozen=True)
class RankedEntry:
    rank: int
    frame: str  # "B15" / "B35"
    entry: ScoreEntry
    rating: int


def ranked_b50(entries: Iterable[ScoreEntry], current: str) -> list[RankedEntry]:
    """按 B15（15 张）→ B35（35 张）的顺序给出榜单，供解释与推分使用。

    `rank` 是枠内名次，两个枠各自从 1 开始，不是 B50 的全局名次。
    """
    split = split_b50(entries, current)
    out: list[RankedEntry] = []
    for i, e in enumerate(split.b15, start=1):
        out.append(RankedEntry(i, "B15", e, entry_rating(e)))
    for i, e in enumerate(split.b35, start=1):
        out.append(RankedEntry(i, "B35", e, entry_rating(e)))
    return out


def lowest_in_frame(entries: Iterable[ScoreEntry], current: str, frame: str) -> ScoreEntry | None:
    """某一枠里最弱的一张 —— 推分时「超过它才涨分」的基准。

    `frame` 只认 `"B15"`，其余取值一律当 B35 处理。池子为空时返回 None。
    """
    split = split_b50(entries, current)
    pool = split.b15 if frame.upper() == "B15" else split.b35
    return pool[-1] if pool else None


def rating_gain_if(entries: Iterable[ScoreEntry], current: str, candidate: ScoreEntry) -> int:
    """把 `candidate` 加进成绩后，总 Rating 的增量；0 表示进不了 B50。

    前后各算一次再相减，而不是直接加 candidate 的分数：新成绩进榜会把原来最弱的一张挤出去，
    净增量可能小于它自身的分数。`entries` 会被取成列表用两遍，可迭代一次也行。
    """
    entries = list(entries)
    before = total_rating(entries, current)
    after = total_rating([*entries, candidate], current)
    return after - before
