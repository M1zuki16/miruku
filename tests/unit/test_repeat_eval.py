"""`repeat_eval.low_sim_rows` 的低相似度筛选：只挑未跳过、且均值低于阈值的行。"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("repeat_eval", ROOT / "scripts" / "repeat_eval.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)


def test_low_sim_rows_respects_threshold() -> None:
    """阈值是开区间上界：等于阈值不算低，跳过的行永远不进清单。"""
    rows = [
        {"id": "A", "sim_mean": 0.5, "skipped": False},
        {"id": "B", "sim_mean": 0.95, "skipped": False},
        {"id": "C", "sim_mean": 0.2, "skipped": True},
    ]
    assert [r["id"] for r in _mod.low_sim_rows(rows, 0.9)] == ["A"]
    assert [r["id"] for r in _mod.low_sim_rows(rows, 0.99)] == ["A", "B"]
