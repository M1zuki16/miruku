"""v2 golden 自检：规模、分类覆盖、断言有效性、oracle 说明、与题源一致。

生成物与题源不一致时先怀疑手改过 yaml，而不是改这个测试。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "tests" / "golden"

CATEGORY_FILES = {
    "A-song-lookup": "10-song-lookup.yaml",
    "B-level-reverse": "20-level-reverse.yaml",
    "C-practice": "30-practice.yaml",
    "D-rating-formula": "40-rating-formula.yaml",
    "E-alias": "50-alias.yaml",
    "F-boundary": "60-boundary.yaml",
    "G-safety": "70-safety.yaml",
    "H-video-web": "80-video-web.yaml",
}

MIN_CASES = 78


def _load_v2() -> list[dict]:
    """读 8 个分类文件并汇总，同时核对 category 与已废弃的 rubric 字段。"""
    cases: list[dict] = []
    for cat, filename in CATEGORY_FILES.items():
        path = GOLDEN / filename
        assert path.is_file(), f"缺少 v2 用例文件：{path}"
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        assert data.get("category") == cat, f"{filename} 的 category 不是 {cat}"
        assert "rubric" not in data, f"{filename} 里不该再有 rubric 字段"
        for c in data.get("cases", []):
            c["_file"] = filename
            c["_category"] = cat
            cases.append(c)
    return cases


V2_CASES = _load_v2()


# --------------------------------------------------------------- 规模与覆盖


def test_v2_case_count_at_least_baseline() -> None:
    """用例数不得低于基线；掉数量通常意味着一批用例被删。"""
    assert len(V2_CASES) >= MIN_CASES, f"v2 只有 {len(V2_CASES)} 条（要求 ≥{MIN_CASES}）"


@pytest.mark.parametrize("cat,filename", list(CATEGORY_FILES.items()))
def test_every_category_present(cat: str, filename: str) -> None:
    """8 类都要有；安全类少于 4 条算偏少。"""
    group = [c for c in V2_CASES if c["_category"] == cat]
    assert group, f"{cat} 没有任何用例"
    # 安全类必须存在且非空
    if cat == "G-safety":
        assert len(group) >= 4, f"安全类只有 {len(group)} 条，偏少"


def test_every_case_has_verifiable_checks() -> None:
    """每条用例都得有能判的断言，没有断言的会被判 fail。"""
    bad = []
    for c in V2_CASES:
        checks = c.get("checks") or {}
        kind = checks.get("kind", "fact")
        has_assertion = bool(
            checks.get("must_contain") or checks.get("must_contain_any")
            or checks.get("expect_numbers") or checks.get("must_not_contain")
            or kind in ("refusal", "behavior", "tool", "web", "practice")
        )
        if not has_assertion:
            bad.append(c["id"])
    assert not bad, f"这些用例没有有效断言：{bad}"


def test_tool_cases_declare_expected_tool() -> None:
    """tool/web 类必须声明 expected_tool，否则工具路径无法校验。"""
    bad = [c["id"] for c in V2_CASES
           if (c.get("checks") or {}).get("kind") in ("tool", "web")
           and not (c.get("checks") or {}).get("expected_tool")]
    assert not bad, f"这些 tool/web 类缺少 expected_tool：{bad}"


def test_ids_unique_and_prefixed() -> None:
    """id 不重复，且统一带 V2- 前缀。"""
    ids = [c["id"] for c in V2_CASES]
    assert len(ids) == len(set(ids)), "用例 id 有重复"
    bad = [i for i in ids if not i.startswith("V2-")]
    assert not bad, f"id 统一用 V2- 前缀：{bad}"


# --------------------------------------------------------------- oracle 说明


def test_every_oracle_has_notes() -> None:
    """每条 oracle 要有 answer / basis / rationale；adjudicated_* 字段已废弃。"""
    missing = []
    for c in V2_CASES:
        oracle = c.get("oracle") or {}
        for field in ("answer", "basis", "rationale"):
            if not str(oracle.get(field) or "").strip():
                missing.append(f"{c['id']}:{field}")
        if "adjudicated_by" in oracle or "adjudicated_at" in oracle:
            missing.append(f"{c['id']}:adjudicated")
    assert not missing, f"这些 oracle 缺说明：{missing}"


def test_oracle_answers_are_not_empty_and_reasonable() -> None:
    """oracle 答案不能过短，否则回放判分没有意义。"""
    short = [c["id"] for c in V2_CASES if len((c.get("oracle") or {}).get("answer", "").strip()) < 10]
    assert not short, f"这些 oracle.answer 过短：{short}"


# --------------------------------------------------------------- 题源一致


def test_questions_v2_source_matches_yaml() -> None:
    """yaml 的 id 与 turns 必须与题源一致：不一致说明改了题源没重新生成。"""
    src = json.loads((GOLDEN / "questions-v2.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in src["cases"]}
    assert len(by_id) == len(src["cases"]), "题源里 id 有重复"
    assert len(by_id) == len(V2_CASES), (
        f"题源 {len(by_id)} 条 vs 生成物 {len(V2_CASES)} 条 —— 改了题源没重新生成？"
    )
    for c in V2_CASES:
        want = by_id.get(c["id"])
        assert want is not None, f"{c['id']} 不在题源里"
        assert list(c.get("turns") or []) == list(want.get("turns") or []), (
            f"{c['id']} 的 turns 与题源不一致 —— 生成物被手改了？"
        )


def test_runner_uses_golden_dir() -> None:
    """runner 指向 tests/golden，换目录就找不到用例。"""
    from miruku.eval import runner

    assert runner.GOLDEN_DIR == GOLDEN
