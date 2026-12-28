"""配置：取值范围与报错话术。

为什么单开一个文件：`Settings` 的边界以前完全没测——`MIRUKU_LLM_MAX_STEPS=0` 会被静默接受
（一次问答连工具都不调就收尾），`MIRUKU_LLM_TIMEOUT=abc` 则把 pydantic 的英文栈甩给用户。
这里钉两件事：越界要拒、拒的时候要说清「该填多少」。
"""

from __future__ import annotations

import pytest

from miruku.config import RANGES, get_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """每个用例自己设环境变量，跑完自动还原，避免互相污染。"""
    for name in RANGES:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    "name,value",
    [
        ("MIRUKU_LLM_MAX_STEPS", "0"),
        ("MIRUKU_LLM_MAX_STEPS", "-3"),
        ("MIRUKU_LLM_MAX_STEPS", "21"),
        ("MIRUKU_LLM_TIMEOUT", "0"),
        ("MIRUKU_LLM_TIMEOUT", "abc"),
        ("MIRUKU_LLM_TIMEOUT", "9999"),
        ("MIRUKU_LLM_TEMPERATURE", "3"),
        ("MIRUKU_MAX_QUERY_CHARS", "0"),
        ("MIRUKU_MAX_QUERY_CHARS", "4001"),
        ("MIRUKU_KB_MIN_COVERAGE", "1.5"),
        ("MIRUKU_RATING_B15_INCLUDE_PREVIOUS", "9"),
    ],
)
def test_out_of_range_value_is_rejected_with_readable_message(monkeypatch, name, value) -> None:
    """越界必须抛 RuntimeError，并点名是哪个环境变量——不是 pydantic 的英文栈。"""
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError) as err:
        get_settings()
    message = str(err.value)
    assert name in message, f"报错没点名变量：{message}"
    assert "应为" in message, f"报错没说该填多少：{message}"
    assert ".env.example" in message, f"报错没给下一步：{message}"


def test_in_range_value_is_accepted(monkeypatch) -> None:
    """边界内照常生效，别把正常值也拦掉。"""
    monkeypatch.setenv("MIRUKU_LLM_MAX_STEPS", "1")
    monkeypatch.setenv("MIRUKU_MAX_QUERY_CHARS", "4000")
    monkeypatch.setenv("MIRUKU_KB_MIN_COVERAGE", "1")
    settings = get_settings()
    assert settings.llm_max_steps == 1
    assert settings.max_query_chars == 4000
    assert settings.kb_min_coverage == 1


def test_defaults_are_inside_ranges() -> None:
    """默认值必须落在自己声明的范围里，否则干净环境就跑不起来。"""
    settings = get_settings()
    assert 1 <= settings.llm_max_steps <= 20
    assert 0 < settings.llm_timeout <= 600
    assert 0.0 <= settings.llm_temperature <= 2.0
    assert 1 <= settings.max_query_chars <= 4000
    assert 0.0 <= settings.kb_min_coverage <= 1.0
    assert 0 <= settings.rating_b15_include_previous <= 3


def test_every_range_is_documented_in_env_example() -> None:
    """出现在报错话术里的变量，`.env.example` 里也得有，否则用户查不到怎么改。"""
    from pathlib import Path

    example = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")
    missing = [name for name in RANGES if name not in example]
    assert not missing, f".env.example 缺这些变量：{missing}"
