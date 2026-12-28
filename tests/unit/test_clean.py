"""`scripts/clean.py` 的评测报告保留策略：只留最近 N 组，别把证据删干净。"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _clean_module():
    """按路径导入脚本，脚本不在包内。"""
    path = ROOT / "scripts" / "clean.py"
    spec = importlib.util.spec_from_file_location("_script_clean", path)
    assert spec and spec.loader, f"无法导入 {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_reports(directory: Path, count: int) -> list[str]:
    """造 count 组报告（每组 .md + .json），返回组名，按时间从旧到新。"""
    stems = [f"eval-2026010{i + 1}-0000{i + 1}" for i in range(count)]
    for index, stem in enumerate(stems):
        for suffix in (".md", ".json"):
            path = directory / f"{stem}{suffix}"
            path.write_text("{}", encoding="utf-8")
            # 逐组递增修改时间，避免同一秒内的排序不确定
            stamp = 1_700_000_000 + index * 60
            os.utime(path, (stamp, stamp))
    return stems


def test_keeps_only_newest_groups(tmp_path, monkeypatch) -> None:
    """12 组、留 10 组：删掉最旧的 2 组（4 个文件），新的一个不动。"""
    mod = _clean_module()
    monkeypatch.setattr(mod, "REPORTS_DIR", tmp_path)
    stems = _make_reports(tmp_path, 12)

    stale = mod.stale_evals(10)
    stale_stems = sorted({path.stem for path in stale})
    assert stale_stems == stems[:2], f"删错了组：{stale_stems}"
    assert len(stale) == 4, "每组是 .md + .json 两份，要一起删"


def test_keep_zero_disables_cleanup(tmp_path, monkeypatch) -> None:
    """`--keep-evals 0` 表示一份都不删，别把用户的评测历史抹掉。"""
    mod = _clean_module()
    monkeypatch.setattr(mod, "REPORTS_DIR", tmp_path)
    _make_reports(tmp_path, 5)
    assert mod.stale_evals(0) == []


def test_fewer_groups_than_keep_is_noop(tmp_path, monkeypatch) -> None:
    """报告组数没到上限时什么都不删。"""
    mod = _clean_module()
    monkeypatch.setattr(mod, "REPORTS_DIR", tmp_path)
    _make_reports(tmp_path, 3)
    assert mod.stale_evals(10) == []


def test_missing_reports_dir_is_not_an_error(tmp_path, monkeypatch) -> None:
    """仓库里没有 reports/（刚 clone）时不该报错。"""
    mod = _clean_module()
    monkeypatch.setattr(mod, "REPORTS_DIR", tmp_path / "nope")
    assert mod.stale_evals(10) == []


@pytest.mark.parametrize("keep", [1, 5])
def test_boundary_keeps_exactly_n(tmp_path, monkeypatch, keep) -> None:
    """留 N 组就是 N 组：多一组少一组都能算对。"""
    mod = _clean_module()
    monkeypatch.setattr(mod, "REPORTS_DIR", tmp_path)
    _make_reports(tmp_path, 6)
    stale = mod.stale_evals(keep)
    assert len({path.stem for path in stale}) == 6 - keep
