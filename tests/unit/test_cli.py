"""CLI 冒烟：`miruku data/status/eval` 能跑通，JSON 里的数字与库一致。

数字口径见 `docs/data.md §4`；不联网，库是临时文件。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少数据集（先跑 uv run python scripts/bootstrap_data.py）"
)


@pytest.fixture()
def cli(tmp_path, monkeypatch):
    from miruku.cli.main import app

    monkeypatch.setenv("MIRUKU_DB_PATH", str(tmp_path / "cli.db"))
    monkeypatch.setenv("MIRUKU_DATA_SOURCE", "site")
    return CliRunner(), app


def test_data_command_json(cli) -> None:
    """`data --json` 的曲数、版本与三服上限必须对得上 `docs/data.md §4.5`，旧值 16668 不许回潮。"""
    runner, app = cli
    r = runner.invoke(app, ["data", "--json"])
    assert r.exit_code == 0, r.output
    payload = json.loads(r.output)
    assert payload["counts"]["songs"] == 1817
    assert payload["current_version"] == "MAGiCAL"
    assert payload["b15_policy"]["include_previous_versions"] == 1
    # B15 含上一版本，与 DXrating 官方规则一致（CiRCLE 起）；16668 是旧固定值，已不再使用。
    # 国服按 dxrating 国服定数+国服版本，日服/国际服按 dxnet。
    assert payload["max_rating_cn"] == 16667
    assert payload["max_rating_jp"] == payload["max_rating_intl"] == 16639
    assert payload["max_rating_cn"] != 16668
    assert "DXrating" in payload["max_rating_basis"]["jp"]
    assert "DXrating" in payload["max_rating_basis"]["cn"]


def test_status_command(cli) -> None:
    """status 至少打印模型与数据两段。"""
    runner, app = cli
    r = runner.invoke(app, ["status"])
    assert r.exit_code == 0
    assert "模型" in r.output and "数据" in r.output


def test_eval_dry_run(cli) -> None:
    """eval 默认只报用例数，不调模型。"""
    runner, app = cli
    r = runner.invoke(app, ["eval"])
    assert r.exit_code == 0
    assert "golden 用例" in r.output

def test_status_json_masks_plaintext_qq(cli) -> None:
    """status、status --json、bind 三条路径都不得回显明文 QQ。"""
    runner, app = cli
    r = runner.invoke(app, ["bind", "--qq", "13800138000", "--token", "dummy", "--mock"])
    assert r.exit_code == 0, r.output
    assert "13800138000" not in r.output
    assert "13****00" in r.output

    out = runner.invoke(app, ["status", "--json"])
    assert out.exit_code == 0, out.output
    assert "13800138000" not in out.output
    assert "13****00" in out.output

    text = runner.invoke(app, ["status"])
    assert "13800138000" not in text.output
    assert "13****00" in text.output
