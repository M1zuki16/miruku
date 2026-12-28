"""tool-calling 循环：工具调用与最终回答的配合、异常捕获、步数上限。

用 ScriptedBackend，不联网。
"""

from __future__ import annotations

from miruku.agent.loop import ScriptedBackend, run_turn, run_turn_stream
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


class _RecordingBackend:
    """记下每次调用拿到的 tools，并按脚本返回（脚本用尽后返回空文本）。"""

    name = "recording"

    def __init__(self, replies: list[dict]):
        self._replies = list(replies)
        self.tools_per_call: list[list[dict]] = []

    def complete(self, messages, tools):
        self.tools_per_call.append(list(tools))
        return self._replies.pop(0) if self._replies else {"content": "", "tool_calls": []}


def _loop_reply() -> dict:
    """一个「永远只想调工具、不给文本」的模型回复。"""
    return {"content": "", "tool_calls": [{"id": "c", "name": "dummy", "arguments": {}}]}


def test_max_steps_finalize_call_withholds_tools() -> None:
    """到上限的收尾那次请求必须不带工具：带着 tools 模型会继续返回 tool_calls，收尾就成了空消息。"""
    backend = _RecordingBackend([_loop_reply(), _loop_reply(), _loop_reply()])
    run_turn(backend, _tools([]), [{"role": "user", "content": "hi"}], max_steps=2)
    # max_steps=2：两次带工具的正式步 + 一次不带工具的收尾
    assert [bool(t) for t in backend.tools_per_call] == [True, True, False]


def test_max_steps_never_leaves_empty_answer() -> None:
    """模型在收尾那轮仍然一言不发时，也要给一句可读的收尾，不能是空串。"""
    backend = ScriptedBackend([_loop_reply(), _loop_reply(), {"content": ""}])
    result = run_turn(backend, _tools([]), [{"role": "user", "content": "hi"}], max_steps=2)
    assert result.stop_reason == "max_steps"
    assert result.final_text.strip(), "收尾不能是空串（前端会显示「（空回答）」）"
    assert "上限" in result.final_text
    assert result.messages[-1] == {"role": "assistant", "content": result.final_text}


def test_max_steps_stream_yields_readable_fallback() -> None:
    """流式同样：收尾事件的文本非空，前端不会渲染成空白气泡。"""
    backend = ScriptedBackend([_loop_reply(), _loop_reply(), {"content": ""}])
    events = list(run_turn_stream(backend, _tools([]), [{"role": "user", "content": "hi"}], max_steps=2))
    texts = [payload for kind, payload in events if kind == "message"]
    done = [payload for kind, payload in events if kind == "done"]
    assert done and done[0].stop_reason == "max_steps"
    assert texts and all(str(t).strip() for t in texts)
    assert "上限" in texts[-1]
