"""B50：按谱面自身版本归类、取前 15 / 前 35、求和，以及推分增量。

口径见 `docs/data.md §4.3`：B15 是池子里的前 15，池子不够深时张数随之变少。
"""

from __future__ import annotations

import pytest

from miruku.domain.b50 import (
    B50_SIZE,
    current_version,
    entry_rating,
    lowest_in_frame,
    previous_versions,
    ranked_b50,
    rating_gain_if,
    split_b50,
    theoretical_max,
    total_rating,
)
from miruku.domain.models import ScoreEntry, VersionInfo

VERSIONS = [
    VersionInfo("CiRCLE PLUS", "CP", "2026-07-01"),
    VersionInfo("MAGiCAL", "MG", "2026-09-17"),
]


def make(sheet_id: str, level: float, ach: float, version: str, ap: bool = False, title: str = "") -> ScoreEntry:
    """造一条成绩，只填用例关心的字段。"""
    return ScoreEntry(
        sheet_id=sheet_id,
        title=title or sheet_id,
        sheet_version=version,
        internal_level=level,
        achievement=ach,
        is_ap=ap,
    )


def test_current_version_is_latest_release() -> None:
    """当前版本取 releaseDate 最大者；输入顺序不影响结果，不硬编码版本名。"""
    assert current_version(VERSIONS) == "MAGiCAL"
    assert current_version(list(reversed(VERSIONS))) == "MAGiCAL"


def test_current_version_rejects_empty() -> None:
    """没有版本时抛错，不能猜一个当前版本。"""
    with pytest.raises(ValueError):
        current_version([])


def test_current_version_rejects_tie() -> None:
    """同日多版本必须抛错：随便挑一个会让 B15 悄悄换掉池子。"""
    tie = [VersionInfo("A", "a", "2026-09-17"), VersionInfo("B", "b", "2026-09-17")]
    with pytest.raises(ValueError):
        current_version(tie)


def test_split_uses_sheet_version_not_song_version() -> None:
    """谱面在旧曲上追加（Re:MASTER），仍按谱面自身版本进 B15。"""
    entries = [make("old-master", 14.0, 1.0, "CiRCLE PLUS"), make("new-remaster", 15.0, 1.0, "MAGiCAL")]
    split = split_b50(entries, "MAGiCAL")
    assert [e.sheet_id for e in split.b15] == ["new-remaster"]
    assert [e.sheet_id for e in split.b35] == ["old-master"]


def test_split_takes_top_n() -> None:
    """B15 取 15、B35 取 35，两张表各自按单曲 Rating 排序；池子计数按归类结果算。"""
    entries = [make(f"c{i}", 13.0 + i * 0.1, 1.0, "MAGiCAL") for i in range(20)]
    entries += [make(f"o{i}", 12.0 + i * 0.1, 1.0, "CiRCLE PLUS") for i in range(50)]
    split = split_b50(entries, "MAGiCAL")
    assert len(split.b15) == 15
    assert len(split.b35) == 35
    assert split.b15_pool == 20 and split.b35_pool == 50
    assert split.b15[0].sheet_id == "c19"  # 定数最高
    assert split.b35[0].sheet_id == "o49"


def test_total_is_sum_not_average() -> None:
    """总 Rating 是两段求和，不是平均。"""
    entries = [make("a", 13.0, 1.0, "MAGiCAL"), make("b", 12.0, 0.97, "CiRCLE PLUS")]
    assert total_rating(entries, "MAGiCAL") == entry_rating(entries[0]) + entry_rating(entries[1])


def test_missing_slots() -> None:
    """缺槽数 = 50 − 已有张数，用于提示谱面不够。"""
    entries = [make("a", 13.0, 1.0, "MAGiCAL")]
    assert split_b50(entries, "MAGiCAL").missing_slots() == B50_SIZE - 1


def test_ranked_order() -> None:
    """榜单把两段排进同一序列，帧名跟随条目本身。"""
    entries = [make("a", 13.0, 1.0, "MAGiCAL"), make("b", 14.0, 1.0, "CiRCLE PLUS")]
    rows = ranked_b50(entries, "MAGiCAL")
    assert rows[0].frame == "B15" and rows[0].entry.sheet_id == "a"
    assert rows[1].frame == "B35" and rows[1].entry.sheet_id == "b"


def test_lowest_in_frame() -> None:
    """每段的最低条目就是推分要挤掉的那张。"""
    entries = [make("strong", 14.9, 1.0, "MAGiCAL"), make("weak", 12.0, 0.9, "MAGiCAL")]
    assert lowest_in_frame(entries, "MAGiCAL", "B15").sheet_id == "weak"


def test_rating_gain_if_new_score() -> None:
    """能挤进 B50 才有增量；挤不进为 0。"""
    entries = [make(f"c{i}", 14.0, 1.0, "CiRCLE PLUS") for i in range(35)]
    base = total_rating(entries, "MAGiCAL")
    better = make("new", 15.0, 1.0, "CiRCLE PLUS")
    worse = make("bad", 10.0, 0.5, "CiRCLE PLUS")
    assert rating_gain_if(entries, "MAGiCAL", better) > 0
    assert rating_gain_if(entries, "MAGiCAL", worse) == 0
    assert base == total_rating(entries, "MAGiCAL")

def test_theoretical_max_respects_b15_pool() -> None:
    """上限必须按 B15 实际池子算：池子浅时上限更低，不能退回 50×最高单曲。"""
    sheets = [(15.0, "MAGiCAL")] + [(14.0, "OLD")] * 60
    got = theoretical_max(sheets, "MAGiCAL")
    single_15 = 338  # 15.0 × 22.4 × 1.005 = 337.68 -> 337，AP +1 = 338
    single_14 = 316  # 14.0 × 22.4 × 1.005 = 315.168 -> 315，AP +1 = 316
    # B15 只有 1 张可用，其余 14 个空位不补；B35 取 35 张 14.0
    assert got == single_15 + 35 * single_14
    # 一定小于 50×最高单曲（这就是 16900 这类错误算法的上界）
    assert got < 50 * single_15


def test_theoretical_max_full_pools() -> None:
    """池子够深时上限 = 15×最高 + 35×次高，逐项可核对。"""
    sheets = [(15.0, "CUR")] * 15 + [(14.9, "OLD")] * 35
    assert theoretical_max(sheets, "CUR") == 15 * 338 + 35 * 336


def test_previous_versions_helper() -> None:
    """上一版本按版本顺序截取：取 0 个是空，越界有多少给多少。"""
    versions = [
        VersionInfo("A", "a", "2026-01-01"),
        VersionInfo("B", "b", "2026-05-01"),
        VersionInfo("C", "c", "2026-09-01"),
    ]
    assert previous_versions(versions, "C", 0) == []
    assert previous_versions(versions, "C", 1) == ["B"]
    assert previous_versions(versions, "C", 5) == ["A", "B"]


def test_theoretical_max_b15_policy_switch() -> None:
    """B15 只算当前版本时池子变浅，上限必须更低；含上一版本才升上去。"""
    sheets = [(15.0, "CUR")] + [(14.9, "PREV")] * 14 + [(14.0, "OLD")] * 40
    only_current = theoretical_max(sheets, "CUR")
    with_prev = theoretical_max(sheets, "CUR", b15_versions={"CUR", "PREV"})
    assert only_current < with_prev
    # 不含上一版本时，B15 只有 1 张可用，其余空位不补
    # B15 只有 1 张（338）；B35 取 PREV 14 张（336）+ OLD 21 张（316）
    assert only_current == 338 + 14 * theoretical_one(14.9) + 21 * theoretical_one(14.0)


def theoretical_one(level: float) -> int:
    """单张谱面的满分（SSS+ 且 AP），供上限断言逐项对账。"""
    from miruku.domain.rating import single_rating

    return single_rating(level, 1.005, is_ap=True).total
