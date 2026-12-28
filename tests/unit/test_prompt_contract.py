"""提示词契约：`prompts/10–40` 必须满足 `docs/prompting.md` 的约定。

与 `scripts/check_prompt_contract.py` 同源，直接导入它的检查函数，本地与 CI 跑同一套
规则。这里额外钉住结构性事实，防止规则被改松。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from miruku.agent.prompts import LAYER_FILES, PROMPT_VERSION, load_layers

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "prompts"
SPEC = ROOT / "docs" / "prompting.md"


def _contract_module():
    """按路径导入检查脚本，脚本不在包内。"""
    path = ROOT / "scripts" / "check_prompt_contract.py"
    spec = importlib.util.spec_from_file_location("_script_check_prompt_contract", path)
    assert spec and spec.loader, f"无法导入 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_contract_has_no_violations() -> None:
    """四层提示词 0 违规，含版本一致性。"""
    mod = _contract_module()
    violations = mod.run(verbose=False)
    assert not violations, "提示词检查未通过：\n" + "\n".join(str(v) for v in violations)


def test_contract_catches_planted_violations(tmp_path: Path) -> None:
    """种进去的违规必须被抓到，否则检查脚本形同虚设。"""
    mod = _contract_module()
    layer = tmp_path / "20-tasks.md"
    layer.write_text(
        "# L2\n\n## 数据铁律\n用插件跑工作流，输出 serverIds。\n",
        encoding="utf-8",
    )
    kinds = {v.kind for v in mod.check_layer(layer)}
    assert "banned-word" in kinds, f"没抓到平台术语：{kinds}"
    assert "internal-field" in kinds, f"没抓到内部字段名：{kinds}"
    assert "missing-section" in kinds, f"没抓到缺失章节：{kinds}"


def test_contract_allows_internal_field_names_in_prohibition_lines() -> None:
    """内部字段名只允许出现在「禁止输出」这类规则行里。"""
    mod = _contract_module()
    assert mod._is_prohibition_line("不输出内部字段名（`dsht_`、`serverIds`）")
    assert not mod._is_prohibition_line("字段 serverIds 表示收录")


def test_four_layers_exist_and_load() -> None:
    """四层文件存在、非空，且能被 load_layers 读出来。"""
    layers = load_layers(PROMPTS)
    assert set(layers) == set(LAYER_FILES), f"层不齐：{sorted(layers)}"
    for key, name in LAYER_FILES.items():
        text = layers[key]
        assert text.strip(), f"{name} 为空"
        assert len(text) > 200, f"{name} 过短（{len(text)} 字）"


def test_prompt_version_declared() -> None:
    """PROMPT_VERSION 必须是三段 semver。"""
    assert PROMPT_VERSION.strip()
    assert PROMPT_VERSION.count(".") == 2, f"PROMPT_VERSION 应是 semver：{PROMPT_VERSION}"


def test_spec_exists_and_precedes_prompts() -> None:
    """设计文档要在，且含四个必备章节：先写文档，再改提示词。"""
    assert SPEC.is_file(), f"缺少提示词设计文档：{SPEC}"
    text = SPEC.read_text(encoding="utf-8")
    for section in ("数字从哪里来", "16 个工具", "改提示词", "内置的失败话术"):
        assert section in text, f"文档缺少章节「{section}」"


def test_spec_covers_all_sixteen_tools() -> None:
    """文档要覆盖全部 16 个工具。"""
    spec = SPEC.read_text(encoding="utf-8")
    expected = {
        "search_songs", "song_detail", "level_lookup", "sheet_stats",
        "theoretical_max_rating", "calc_single_rating", "required_achievement",
        "practice_catalog", "resolve_alias", "video_query", "bilibili_search",
        "web_search", "arcade_lookup", "kb_search", "b50_summary", "update_score",
    }
    assert len(expected) == 16, len(expected)
    missing = [n for n in expected if n not in spec]
    assert not missing, f"规格没覆盖这些工具：{missing}"


def test_total_size_reduced_from_baseline() -> None:
    """体积比重写前的 21,481 B 明显下降，防止回涨。"""
    total = sum((PROMPTS / n).stat().st_size for n in LAYER_FILES.values())
    assert total < 21_481, f"提示词体积没有下降：{total} B"
    assert total <= 17_000, f"提示词体积偏大：{total} B（重写后应 ≤17,000 B）"


def test_no_line_exceeds_readable_length() -> None:
    """单行过长模型难以引用，超过 600 字要拆。"""
    for name in LAYER_FILES.values():
        for i, line in enumerate((PROMPTS / name).read_text(encoding="utf-8").splitlines(), 1):
            assert len(line) <= 600, f"{name}:{i} 行过长（{len(line)} 字）"


@pytest.mark.parametrize("name", sorted(LAYER_FILES.values()))
def test_each_layer_starts_with_heading(name: str) -> None:
    """每层首行是一级标题，拼接后层级清楚。"""
    first = (PROMPTS / name).read_text(encoding="utf-8").splitlines()[0]
    assert first.startswith("# "), f"{name} 首行不是一级标题：{first!r}"


@pytest.mark.parametrize("name", sorted(LAYER_FILES.values()))
def test_each_layer_has_no_bom(name: str) -> None:
    """层文件不能带 BOM：BOM 会被原样拼进 system prompt 开头。"""
    raw = (PROMPTS / name).read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"{name} 带 UTF-8 BOM"


def test_rule_numbers_are_transcribed_not_recomputed() -> None:
    """「过程只转述、不自己乘」同时写在规格与 L4。

    加这条是因为验收抽查里出现过两次「最终数字对、中间过程错」：
    `floor(296.81)`（实际 296.808…）与 `14.0 × 100.0% × 20.89`（系数 20.89 不存在）。
    """
    spec = SPEC.read_text(encoding="utf-8")
    l4 = (PROMPTS / "40-format.md").read_text(encoding="utf-8")
    assert "只转述" in spec and "不自己补系数" in spec, "规格 §2.1 缺「转述不重算」"
    assert "只转述" in l4 and "rating_at_percent" in l4, "L4 数值段缺转述规则"