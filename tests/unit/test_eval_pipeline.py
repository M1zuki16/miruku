"""评测流水线：用例加载、oracle 回放、报告产物、tool 类跳过。

不调用任何模型。这里失败通常说明 checks 与 oracle 对不上，先看用例，别改实现。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from miruku.config import Settings
from miruku.eval import runner

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少 data/raw/dxdata_v1_site.json（先跑 uv run python scripts/bootstrap_data.py）"
)


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path_factory.mktemp("db") / "miruku.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    context = build_context(settings)
    yield context
    context.close()


def test_load_cases_v2() -> None:
    """默认用例 88 条、每条都有 oracle、id 统一 V2- 前缀，且没有自动跳过的 style 类。"""
    cases = runner.load_cases()
    assert len(cases) == 88, f"用例数变了：{len(cases)}"
    assert sum(1 for c in cases if c.oracle_available) == 88, "每条用例都应有 oracle"
    assert all(c.id.startswith("V2-") for c in cases), "用例 id 应以 V2- 开头"
    kinds = {c.kind for c in cases}
    assert "style" not in kinds, "没有自动跳过的 style 类；人工评审类走 practice/behavior"


def test_default_cases_are_loadable() -> None:
    """默认用例只从 tests/golden 加载，不依赖别的目录。"""
    cases = runner.load_cases()
    assert cases
    assert runner.GOLDEN_DIR.name == "golden"


def test_replay_pipeline_passes_numeric(ctx, tmp_path) -> None:
    """oracle 回放下 fact/numeric 全过，报告里带数值类统计。"""
    cases = runner.load_cases()
    backend = runner.ReplayBackend(cases)
    results = runner.run_all(ctx, backend, cases)
    stats = runner.summarize(results)
    # 回放自己的 oracle，数值类必须 100%（说明 checks 和 oracle 是一致的）
    assert stats["numeric_pass_rate"] == 1.0, [
        (r.id, r.reasons) for r in results if not r.passed and r.kind in ("fact", "numeric")
    ]
    # 回放里没有被判 fail 的用例（H 类因无工具轨迹而 skip，属预期）
    failed = [(r.id, r.reasons) for r in results if not r.passed and not r.skipped]
    assert not failed, f"回放出现失败：{failed}"
    path = runner.write_report(results, ctx.settings, out_dir=tmp_path, backend_name="replay")
    text = path.read_text(encoding="utf-8")
    assert "评测报告" in text and "数值类" in text


def test_report_writes_markdown_and_json(ctx, tmp_path) -> None:
    """报告同时写 Markdown 与 JSON，JSON 逐条对应结果。"""
    cases = runner.load_cases()
    results = runner.run_all(ctx, runner.ReplayBackend(cases), cases, limit=3)
    path = runner.write_report(results, ctx.settings, out_dir=tmp_path, backend_name="replay")
    text = path.read_text(encoding="utf-8")
    assert "评测报告" in text and "跳过" in text
    payload = json.loads((tmp_path / f"{path.stem}.json").read_text(encoding="utf-8"))
    assert len(payload["results"]) == len(results)
    assert payload["results"][0]["id"]


def test_tool_only_cases_skip_in_replay(ctx) -> None:
    """只靠工具轨迹断言的用例在回放下必须 skip：没有轨迹就不能算 PASS。"""
    cases = [c for c in runner.load_cases() if c.checks.get("kind") in ("tool", "web")]
    assert cases, "应当有 tool/web 类用例"
    backend = runner.ReplayBackend(cases)
    results = runner.run_all(ctx, backend, cases)
    assert all(r.skipped for r in results), [r.id for r in results if not r.skipped]
