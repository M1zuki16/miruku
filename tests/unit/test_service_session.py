"""会话服务：会话隔离、轮次裁剪、tool 配对与 reset。

需要数据集：干净检出先跑 `uv run python scripts/bootstrap_data.py`。
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

requires_dataset = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少数据集（先跑 uv run python scripts/bootstrap_data.py）"
)


@pytest.fixture()
def service(tmp_path):
    from miruku.agent.loop import ScriptedBackend
    from miruku.config import Settings
    from miruku.service import ChatService

    settings = Settings(
        db_path=tmp_path / "m.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )

    def factory(_settings):
        return ScriptedBackend([{"content": "回答", "tool_calls": []}])

    svc = ChatService(settings=settings, backend_factory=factory)
    yield svc
    svc.close()


@requires_dataset
def test_ask_returns_text(service) -> None:
    """一次提问能拿到最终文本。"""
    result = service.ask("你好", "u1")
    assert result.final_text == "回答"


@requires_dataset
def test_sessions_are_isolated(service) -> None:
    """两个 session_id 的消息各自独立，不串。"""
    service.ask("A", "u1")
    service.ask("B", "u2")
    assert len(service._sessions) == 2
    assert service._sessions["u1"].messages[1]["content"] == "A"
    assert service._sessions["u2"].messages[1]["content"] == "B"


@requires_dataset
def test_session_keeps_last_10_rounds(service) -> None:
    """裁剪后非系统消息不超过 20 条。"""
    for i in range(12):
        service.ask(f"q{i}", "u1")
    non_system = [m for m in service._sessions["u1"].messages if m["role"] != "system"]
    assert len(non_system) <= 20


@requires_dataset
def test_reset_clears_session(service) -> None:
    """reset 后会话从表里移除。"""
    service.ask("hi", "u1")
    service.reset("u1")
    assert "u1" not in service._sessions


@requires_dataset
def test_trim_rounds_keeps_tool_pairs() -> None:
    """按 user 轮次裁而不是按条数：轮首是 user，tool 结果与 tool_call 成对，默认留 8 轮。"""
    from miruku.service import _trim_rounds

    msgs = [{"role": "system", "content": "s"}]
    for i in range(12):
        msgs += [
            {"role": "user", "content": f"q{i}"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function",
                                                                  "function": {"name": "x", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": f"c{i}", "name": "x", "content": "{}"},
            {"role": "assistant", "content": "a"},
        ]
    out = _trim_rounds(msgs, 8)
    assert out[0]["role"] == "system" and out[1]["role"] == "user"
    known = set()
    for m in out[1:]:
        if m["role"] == "assistant":
            known |= {c["id"] for c in m.get("tool_calls", [])}
        elif m["role"] == "tool":
            assert m["tool_call_id"] in known, "tool 消息没有对应的 tool_calls"
    users = [m for m in out if m["role"] == "user"]
    assert len(users) == 8, "应当保留最近 8 个 user 轮"
    assert len(out) <= 8 * 4 + 1
