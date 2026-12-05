"""首跑检查：照 README 复制 `.env.example` 不能把人带进 mock。

示例里 `MIRUKU_MOCK` 必须是 0，否则用户第一句只会看到「（mock）已收到」。
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from miruku.config import Settings

ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = ROOT / ".env.example"
CHECK_SCRIPT = ROOT / "scripts" / "check_env_example.py"
KEY_RE = re.compile(r"^(MIRUKU_[A-Z0-9_]+)=(.*)$")


def example_values() -> dict[str, str]:
    """解析 `.env.example` 的 KEY=VALUE，忽略注释与空行。"""
    values: dict[str, str] = {}
    for raw in ENV_EXAMPLE.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = KEY_RE.match(line)
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def test_env_example_does_not_enable_mock() -> None:
    """示例里 MIRUKU_MOCK 必须是 0。"""
    assert example_values().get("MIRUKU_MOCK", "") == "0"


def test_settings_from_env_example_stays_out_of_mock() -> None:
    """按示例加载 Settings 后 mock 必须为假。"""
    settings = Settings(_env_file=str(ENV_EXAMPLE))
    assert settings.mock is False, "照 README 复制 .env.example 后仍是 mock，用户只会看到「（mock）已收到」"


def test_readme_tells_user_to_keep_mock_off() -> None:
    """README 配模型那段要写明复制后确认 MIRUKU_MOCK=0。"""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "MIRUKU_MOCK=0" in readme, "README 的配模型段落要明确提醒复制后确认 MIRUKU_MOCK=0"


def test_check_script_fails_when_example_enables_mock(tmp_path: Path, monkeypatch, capsys) -> None:
    """检查脚本自身要能拦住「示例默认 mock」的回归，否则改了示例也没人发现。"""
    spec = importlib.util.spec_from_file_location("check_env_example_under_test", CHECK_SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    bad = tmp_path / ".env.example"
    bad.write_text("MIRUKU_MOCK=1\n", encoding="utf-8")
    monkeypatch.setattr(module, "ENV_EXAMPLE", bad)

    assert module.main() == 1
    assert "MIRUKU_MOCK=1" in capsys.readouterr().out
