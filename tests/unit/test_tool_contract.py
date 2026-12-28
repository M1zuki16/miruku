"""工具契约：16 个工具的 schema 与 handler 签名一致，且提示词里都点了名。

为什么要有：`docs/architecture.md §7` 写着「工具 schema 与 handler 签名一致」由测试守，
但此前只有 `regressions/test_level_contract.py` 管定数口径那一族，签名层面没有护栏——
改工具时把参数改名、schema 没跟上，模型会调出一个必然 `TypeError` 的调用，而单测全绿。

不测什么：不测具体返回字段的业务含义（那些在 `test_*_tools` 与 golden 里）。
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DOC = ROOT / "prompts" / "30-tools.md"

#: 注册表里的 16 个工具。数量变化要显式改这里并同步 `docs/prompting.md §3`。
EXPECTED_TOOLS = {
    "arcade_lookup", "b50_summary", "bilibili_search", "calc_single_rating",
    "kb_search", "level_lookup", "practice_catalog", "required_achievement",
    "resolve_alias", "search_songs", "sheet_stats", "song_detail",
    "theoretical_max_rating", "update_score", "video_query", "web_search",
}

#: handler 内部参数：由注册时 `partial` 绑掉，不出现在 schema 里，也不能出现在 `required`。
INTERNAL_PARAMS = {"ctx"}


@pytest.fixture(scope="module")
def tools():
    """装配一次工具表（内存即用，不联网）。"""
    from miruku.app import build_context

    ctx = build_context()
    try:
        yield ctx.tools
    finally:
        ctx.close()


def test_registry_has_exactly_the_documented_tools(tools) -> None:
    """注册表就是这 16 个，多一个少一个都要显式改文档。"""
    assert set(tools) == EXPECTED_TOOLS
    assert len(tools) == 16


def test_schema_params_exist_on_handler(tools) -> None:
    """schema 里声明的每个参数，handler 都必须真的接收：否则模型一调就是 TypeError。"""
    for name, tool in sorted(tools.items()):
        handler_params = set(inspect.signature(tool.handler).parameters)
        declared = set(tool.parameters.get("properties") or {})
        unknown = declared - handler_params
        assert not unknown, f"{name}: schema 声明了 handler 不接收的参数 {sorted(unknown)}"


def test_required_params_exist_on_handler(tools) -> None:
    """`required` 里的参数同样必须存在，否则 `required` 会指向一个不存在的键。"""
    for name, tool in sorted(tools.items()):
        handler_params = set(inspect.signature(tool.handler).parameters)
        required = set(tool.parameters.get("required") or ())
        assert required <= handler_params, f"{name}: required 含不存在的参数 {sorted(required - handler_params)}"


def test_schema_never_exposes_internal_params(tools) -> None:
    """`ctx` 这类内部参数不能漏进 schema：把连接对象描述给模型没有任何意义。"""
    for name, tool in sorted(tools.items()):
        declared = set(tool.parameters.get("properties") or {})
        assert not (declared & INTERNAL_PARAMS), f"{name}: schema 暴露了内部参数"


def test_every_tool_is_named_in_prompt(tools) -> None:
    """提示词 `30-tools.md` 必须点名每个工具，否则模型不知道它存在（等于没注册）。"""
    text = TOOLS_DOC.read_text(encoding="utf-8")
    missing = sorted(name for name in EXPECTED_TOOLS if name not in text)
    assert not missing, f"提示词里没有这些工具：{missing}"


def test_handler_returns_dict_with_kwargs_only(tools) -> None:
    """工具一律 `handler(**kwargs)` 风格：位置参数会让 `loop` 的参数映射对不上。"""
    for name, tool in sorted(tools.items()):
        for param in inspect.signature(tool.handler).parameters.values():
            if param.name in INTERNAL_PARAMS:
                continue
            assert param.kind in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            ), f"{name}: 参数 {param.name} 不是可关键字传参的形式"
