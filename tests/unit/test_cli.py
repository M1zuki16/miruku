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


def test_missing_dataset_fails_with_guidance_not_traceback(tmp_path, monkeypatch) -> None:
    """没有数据集时 `data` 必须给一句可执行指引（EXIT 1），不许把栈打给用户。

    以前七处 `build_context` 全是裸调，缺数据直接抛 typer 富文本栈；
    模块头注释承诺的却是「提示怎么建库，而不是抛异常」。
    """
    from miruku.cli.main import app

    monkeypatch.setenv("MIRUKU_DB_PATH", str(tmp_path / "empty.db"))
    monkeypatch.setenv("MIRUKU_DATA_SOURCE", "site")
    monkeypatch.setenv("MIRUKU_SITE_PATH", str(tmp_path / "nope.json"))
    for name in ("MIRUKU_DXDATA_PATH", "MIRUKU_GITHUB_PATH", "MIRUKU_V2_COMPACT_PATH"):
        monkeypatch.setenv(name, str(tmp_path / "nope.json"))

    r = CliRunner().invoke(app, ["data"])
    assert r.exit_code == 1
    assert "没有可用数据集" in r.output
    assert "bootstrap_data.py" in r.output
    assert "Traceback" not in r.output


def test_unusable_db_path_fails_with_guidance(tmp_path, monkeypatch) -> None:
    """`MIRUKU_DB_PATH` 指到目录时给一句人话，而不是 sqlite3 的英文原文加栈。"""
    from miruku.cli.main import app

    monkeypatch.setenv("MIRUKU_DB_PATH", str(tmp_path))  # 目录，不是文件
    r = CliRunner().invoke(app, ["status"])
    assert r.exit_code == 1
    assert "数据库打不开" in r.output
    assert "MIRUKU_DB_PATH" in r.output
    assert "Traceback" not in r.output


def test_data_b15_policy_line_is_human_readable(cli) -> None:
    """`data` 的 B15 口径写成一句人话，不再把 Python dict repr 甩给用户。"""
    runner, app = cli
    r = runner.invoke(app, ["data"])
    assert r.exit_code == 0, r.output
    assert "B15 口径：国服" in r.output
    assert "include_previous_versions" not in r.output


def test_status_reports_snapshot_separately_from_binding(cli) -> None:
    """绑定与成绩快照是两件事：只跑过 df_sync 时也要说清「我的 B50」是否可用。"""
    runner, app = cli
    r = runner.invoke(app, ["status"])
    assert r.exit_code == 0, r.output
    assert "成绩快照：" in r.output

    # --json 与 GET /status 对齐：两个入口都带 snapshot，脚本不用自己猜
    j = runner.invoke(app, ["status", "--json"])
    assert j.exit_code == 0, j.output
    payload = json.loads(j.output)
    assert set(payload["snapshot"]) == {"available", "fetched_at", "rating", "record_count"}
    assert payload["snapshot"]["available"] is False  # 临时库，没有快照


def test_ask_mock_never_claims_tools_ran(cli) -> None:
    """mock 路径一次工具都没调，话术不许写成「工具链路可用」。"""
    runner, app = cli
    r = runner.invoke(app, ["ask", "定数 13.7 打 100.3% 多少分", "--mock"])
    assert r.exit_code == 0, r.output
    assert "没有调用模型" in r.output
    assert "工具链路可用" not in r.output
