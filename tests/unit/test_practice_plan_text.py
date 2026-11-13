"""追问批次的 plan_text 长度：首批 ≤ 500 字，追问 ≤ 340 字且不复读口径。

用户原话是「这两次模型给出了同样的乐曲」。同曲重复解决之后，第二轮若再把整段口径
端一遍，等于换一堵墙。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from miruku.agent.tools import ToolContext, build_tools
from miruku.config import Settings
from miruku.domain.practice import RecommendationLedger

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少 data/raw/dxdata_v1_site.json（先跑 uv run scripts/bootstrap_data.py）"
)

#: 用户原话里的两次提问参数（14000 → 15000）
_STALE_RECAP = ("按 B50 折算", "各评级达到平均线", "若用 15 张谱分摊", "定数→预计单曲 Rating 对照")


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path_factory.mktemp("practice_text") / "miruku.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    context = build_context(settings)
    yield context
    context.close()


def _tool(ctx, ledger: RecommendationLedger | None = None):
    """取带账本的 practice_catalog。"""
    tool_ctx = ToolContext(conn=ctx.conn, kb=ctx.kb, wiki=ctx.wiki,
                           settings=ctx.settings, region_server="cn", practice_ledger=ledger)
    return build_tools(tool_ctx)["practice_catalog"]


def _titles(out: dict) -> list[str]:
    """把三档候选拍平成曲名列表。"""
    return [item["title"] for songs in out["songs"].values() for item in songs]


def test_first_batch_text_fits_500_chars(ctx, full_local_dataset) -> None:
    """首批正文 ≤ 500 字、≤ 7 行，三档名、曲名与达标定数都要在。"""
    out = _tool(ctx).handler(current_rating=14000, target_rating=15000)
    text = out["plan_text"]
    assert len(text) <= 500, f"首轮 plan_text {len(text)} 字，超过 500；用户会看到一大段口径"
    assert len(text.splitlines()) <= 7
    # 三档、曲名、定数都要在
    for tier in ("稳分区", "主练区", "挑战区"):
        assert tier in text
    for title in _titles(out):
        assert title in text
    assert "13.4" in text  # SSS+ 达标定数
    if out["avg_available"]:  # 有水鱼样本时，拟合/全服均也要露出来
        assert "拟合" in text and "均 " in text


def test_second_batch_does_not_repeat_the_recap(ctx, full_local_dataset) -> None:
    """追问批次 ≤ 340 字，且不再复读口径段落。"""
    ledger = RecommendationLedger()
    tool = _tool(ctx, ledger)
    first = tool.handler(current_rating=14000, target_rating=15000)
    second = tool.handler(current_rating=14000, target_rating=15000)

    assert set(_titles(first)).isdisjoint(_titles(second))
    text = second["plan_text"]
    assert len(text) <= 340, f"追问批次 plan_text {len(text)} 字，仍在复读口径"
    assert "第 2 批" in text
    for stale in _STALE_RECAP:
        assert stale not in text, f"追问批次又复读了「{stale}」"
    # 三档仍然要在（压缩 ≠ 丢信息）
    for tier in ("稳分区", "主练区", "挑战区"):
        assert tier in text


def test_candidate_line_keeps_numbers_and_trims_difficulty_label() -> None:
    """候选行保留数字（拟合、均），省略 MASTER 二字，例外难度才标出来。"""
    from miruku.agent.tools.practice import _candidate_text
    from miruku.domain.practice import Candidate

    master = Candidate(title="曲A", type="DX", difficulty="MASTER", level_text="13+",
                       internal_level=13.7, fit_level=13.31, avg_achievement=99.96)
    remaster = Candidate(title="曲B", type="DX", difficulty="Re:MASTER", level_text="14",
                         internal_level=14.0, fit_level=13.84, avg_achievement=98.97)
    a, b = _candidate_text(master), _candidate_text(remaster)
    assert a.startswith("曲A（13.7")
    assert "拟合 13.31" in a and "均 99.96%" in a
    assert "MASTER" not in a  # 绝大多数是 MASTER，省掉这两个字
    assert "Re:MASTER 14.0" in b  # 例外难度要标出来
