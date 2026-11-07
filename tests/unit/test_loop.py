"""tool-calling 循环：工具调用与最终回答的配合、异常捕获、步数上限。

用 ScriptedBackend，不联网。
"""

from __future__ import annotations

from miruku.agent.loop import ScriptedBackend, run_turn
from miruku.agent.tools import Tool

SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": []}


def _tools(sink: list[dict]):
    """造一个会记录调用的工具集。"""
    def handler(**kwargs):
        sink.append(kwargs)
        return {"ok": True, "echo": kwargs}

    return tools_for(handler)


def tools_for(handler):
    """单工具替身，记录 handler 收到的参数。"""
    return {"dummy": Tool("dummy", "测试工具", SCHEMA, handler)}


def test_tool_call_then_final_answer() -> None:
    """一次工具调用后收敛到最终回答，消息序列为 user/assistant/tool/assistant。"""
    backend = ScriptedBackend([
        {"content": "", "tool_calls": [{"id": "c1", "name": "dummy", "arguments": {"x": 1}}]},
        {"content": "最终回答"},
    ])
    calls: list[dict] = []
    result = run_turn(backend, _tools(calls), [{"role": "user", "content": "hi"}], max_steps=4)
    assert result.final_text == "最终回答"
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].ok is True
    assert calls == [{"x": 1}]
    assert [m["role"] for m in result.messages] == ["user", "assistant", "tool", "assistant"]


def test_unknown_tool_is_recorded_not_fatal() -> None:
    """模型调不存在的工具只记一次失败，不中断整轮。"""
    backend = ScriptedBackend([
        {"content": "", "tool_calls": [{"id": "c1", "name": "nope", "arguments": {}}]},
        {"content": "用现有信息回答"},
    ])
    result = run_turn(backend, _tools([]), [{"role": "user", "content": "hi"}], max_steps=4)
    assert result.tool_calls[0].ok is False
    assert result.final_text == "用现有信息回答"


def test_tool_exception_is_captured() -> None:
    """工具抛异常被捕获并记进结果，模型仍能给出降级回答。"""
    def boom(**kwargs):
        raise ValueError("炸了")

    backend = ScriptedBackend([
        {"content": "", "tool_calls": [{"id": "c1", "name": "dummy", "arguments": {}}]},
        {"content": "降级回答"},
    ])
    result = run_turn(backend, tools_for(boom), [{"role": "user", "content": "hi"}], max_steps=4)
    assert result.tool_calls[0].ok is False
    assert "ValueError" in (result.tool_calls[0].error or "")
    assert result.final_text == "降级回答"


def test_max_steps_forces_finish() -> None:
    """到步数上限强制收尾，stop_reason 记为 max_steps。"""
    loop_call = {"content": "", "tool_calls": [{"id": "c", "name": "dummy", "arguments": {}}]}
    backend = ScriptedBackend([loop_call, loop_call, {"content": "收尾"}])
    result = run_turn(backend, _tools([]), [{"role": "user", "content": "hi"}], max_steps=2)
    assert result.stop_reason == "max_steps"
    assert result.final_text == "收尾"
    assert len(result.tool_calls) == 2


def test_multiple_tool_calls_in_one_step() -> None:
    """一步里的多个工具调用按顺序执行，参数不串。"""
    backend = ScriptedBackend([
        {"content": "", "tool_calls": [
            {"id": "c1", "name": "dummy", "arguments": {"x": 1}},
            {"id": "c2", "name": "dummy", "arguments": {"x": 2}},
        ]},
        {"content": "done"},
    ])
    calls: list[dict] = []
    result = run_turn(backend, _tools(calls), [{"role": "user", "content": "hi"}], max_steps=4)
    assert len(result.tool_calls) == 2
    assert calls == [{"x": 1}, {"x": 2}]
