"""工具失败语义：返回值/异常 → ToolCallRecord → SSE `tool_end` 的脱敏契约。

全部用 ScriptedBackend 与假工具，不联网、不调用真实模型、不依赖数据库。
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from miruku.agent.loop import ScriptedBackend, ToolCallRecord, run_turn, run_turn_stream
from miruku.agent.tools import Tool
from miruku.config import Settings
from miruku.service import ChatService

_SCHEMA = {"type": "object", "properties": {}, "required": []}


def _tools(handler, name: str = "dummy") -> dict[str, Tool]:
    return {name: Tool(name, "测试工具", _SCHEMA, handler)}


def _fake_ctx(tools: dict[str, Tool]):
    """API/ChatService 只需要这些属性；测试不建数据库。"""
    return SimpleNamespace(
        settings=Settings(_env_file=None, mock=False),
        system_prompt="你是测试助手。",
        tools=tools,
    )


class _ObservingService(ChatService):
    """真实 ChatService.stream，只把每轮请求的工具换成替身并记下 yield 的原始事件。"""

    def __init__(self, ctx, tools: dict[str, Tool], backend) -> None:
        super().__init__(
            settings=Settings(_env_file=None, mock=False),
            ctx=ctx,
            backend_factory=lambda _settings: backend,
        )
        self._tools_override = tools
        self.observed: list[tuple[str, Any]] = []

    def _request_ctx(self, region, practice_ledger=None):
        return None, self._tools_override

    def stream(self, text: str, session_key: str = "default", region: str | None = None):
        for event in super().stream(text, session_key, region):
            self.observed.append(event)
            yield event


def _parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in text.replace("\r\n", "\n").strip().split("\n\n"):
        lines = block.splitlines()
        name = next(line[len("event: "):] for line in lines if line.startswith("event: "))
        data = next(line[len("data: "):] for line in lines if line.startswith("data: "))
        events.append((name, json.loads(data)))
    return events


def _payload(events, kind: str, index: int = 0):
    return next(payload for name, payload in events if name == kind) if index == 0 else [
        payload for name, payload in events if name == kind
    ][index]


def _tool_call(name: str = "dummy", arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"content": "", "tool_calls": [{"id": "c1", "name": name, "arguments": arguments or {}}]}


@pytest.fixture()
def api(monkeypatch):
    """隔离 API 的单例与环境口令，不碰真实数据库/模型。"""
    from miruku.api import main as main_module

    monkeypatch.setattr(main_module, "_configured_token", lambda: "")
    monkeypatch.setattr(main_module, "_ctx", None)
    monkeypatch.setattr(main_module, "_service", None)
    return main_module


# ---------------------------------------------------------------------------
# loop / ChatService：返回值和异常都要如实记进服务端 record，模型消息不变
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        ({"ok": False, "error": "B站检索暂时不可用", "search_url": "https://example.invalid"}, "B站检索暂时不可用"),
        ({"error": "上游返回空结果"}, "上游返回空结果"),
        ({"error": "  两端有空白  "}, "两端有空白"),
        ({"ok": False, "error": ""}, "工具返回失败但未提供原因"),
        ({"ok": False, "stage": "confirm_required", "hint": "先确认"}, "confirm_required"),
        ({"available": False, "note": "本机还没有机厅索引；先运行 scripts/arcade_sync.py"}, "本机还没有机厅索引；先运行 scripts/arcade_sync.py"),
        ({"error": 503}, "503"),
    ],
)
def test_returned_failure_marks_record_and_keeps_model_message(payload, expected_error) -> None:
    """ok:false / 非空 error / available:false 记失败；原始结果与步数原样给模型。"""
    messages = [{"role": "user", "content": "查一下"}]
    backend = ScriptedBackend([_tool_call(), {"content": "降级回答"}])

    events = list(run_turn_stream(backend, _tools(lambda **_: payload), messages, max_steps=4))
    record = _payload(events, "tool_end")
    done = _payload(events, "done")

    assert isinstance(record, ToolCallRecord)
    assert record.ok is False
    assert record.error == expected_error
    # 流式 tool_end 与 done.tool_calls 是同一条 record，不是复制出来的摘要。
    assert record is done.tool_calls[0]
    assert done.steps == 2 and done.stop_reason == "assistant"
    assert backend.calls[1][-1] == {
        "role": "tool",
        "tool_call_id": "c1",
        "name": "dummy",
        "content": json.dumps(payload, ensure_ascii=False),
    }
    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "assistant"]


@pytest.mark.parametrize(
    "payload",
    [
        {"ok": True, "value": 42},
        {"ok": True, "warning": "缓存较旧，但不影响这次查询"},
        {"ok": True, "verify_error": "TimeoutError", "records": None, "note": "写入已提交但回读失败"},
        {"ok": True, "snapshot_error": "OperationalError: locked"},
        {"found": False, "hits": [], "note": "百科语料未安装（data/wiki/SOURCES.json 缺失）"},
        {"available": True, "items": []},
        {"ok": "false", "error": "   "},
        {"error": ""},
        {"error": None},
    ],
)
def test_successful_or_nonfatal_results_stay_ok(payload) -> None:
    """成功附注、未命中、已写入但回读失败都不能被误判为失败。"""
    events = list(run_turn_stream(
        ScriptedBackend([_tool_call(), {"content": "完成"}]),
        _tools(lambda **_: payload),
        [{"role": "user", "content": "x"}],
        max_steps=4,
    ))
    record = _payload(events, "tool_end")
    assert record.ok is True
    assert record.error is None


def test_exception_is_recorded_raw_for_server_but_loop_does_not_raise() -> None:
    """handler 抛出原始异常时 record.error 保留给服务端，模型消息仍是统一 error 结构。"""
    raw = "TimeoutError: https://api.example.invalid/v1?api_key=sk-live-SECRET-42 ReadTimeout"

    def boom(**_):
        raise TimeoutError(raw)

    messages = [{"role": "user", "content": "x"}]
    result = run_turn(
        ScriptedBackend([_tool_call(), {"content": "稍后再试"}]),
        _tools(boom),
        messages,
        max_steps=4,
    )
    assert result.tool_calls[0].ok is False
    assert result.tool_calls[0].error == f"TimeoutError: {raw}"
    assert "sk-live-SECRET-42" in result.tool_calls[0].error
    assert result.final_text == "稍后再试"
    assert messages[-2]["role"] == "tool" and "sk-live-SECRET-42" in messages[-2]["content"]


def test_non_stream_run_turn_uses_same_failure_contract() -> None:
    """非流式 run_turn 共用 helper：返回值失败同样 ok=False。"""
    result = run_turn(
        ScriptedBackend([_tool_call(), {"content": "降级"}]),
        _tools(lambda **_: {"ok": False, "error": "上游暂不可用"}),
        [{"role": "user", "content": "x"}],
        max_steps=4,
    )
    assert result.tool_calls[0].ok is False
    assert result.tool_calls[0].error == "上游暂不可用"


# ---------------------------------------------------------------------------
# 分类 / 重试建议：只给固定文案与布尔值，原始文本不参与输出
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "tool_name", "category", "retryable"),
    [
        ("TimeoutError: upstream timed out api_key=sk-live-SECRET-42", "web_search", "timeout", True),
        ("RuntimeError: HTTP 429 Too Many Requests request_id=req-secret", "web_search", "rate_limit", True),
        ("ConnectionRefusedError: [WinError 10061] target 10.0.0.5", "web_search", "network", True),
        ("SSLError: certificate verify failed sk-live-SECRET-42", "web_search", "network", True),
        ("RuntimeError: AuthenticationError: Error code 401 api_key=sk-live-SECRET-42", "web_search", "auth", False),
        ("PermissionError: [Errno 13] Permission denied: 'C:\\internal\\secret.py'", "web_search", "auth", False),
        ("ModuleNotFoundError: No module named 'internal_pkg'", "web_search", "config", False),
        ("ValueError: 写入未启用（MIRUKU_DIVINGFISH_ENABLE_WRITE=false）", "update_score", "config", False),
        ("RuntimeError: B站检索暂时不可用 sk-live-SECRET-42", "bilibili_search", "bilibili_unavailable", True),
        ("RuntimeError: 官方与第三方情报源都没有取到内容", "official_intel", "intel_empty", True),
        ("ValueError: 未知工具: nope", "nope", "unknown_tool", False),
        ("confirm_required", "update_score", "confirm_required", False),
        ("RuntimeError: HTTP 503 Service Unavailable", "web_search", "unavailable", True),
        ("RuntimeError: 完全不知道出了什么事 sk-live-SECRET-42", "web_search", "generic", True),
        ("", "web_search", "generic", True),
        # 非幂等写入：超时/限流/未知原因都不能建议“直接重试”。
        ("TimeoutError: ReadTimeout https://api.example.invalid?api_key=sk-live-SECRET-42", "update_score", "write_uncertain", False),
        ("RuntimeError: RateLimitError HTTP 429", "update_score", "write_uncertain", False),
        ("RuntimeError: mystery sk-live-SECRET-42", "update_score", "write_uncertain", False),
    ],
)
def test_failure_classification_matrix(raw, tool_name, category, retryable) -> None:
    from miruku.api.main import _TOOL_FAILURE_MESSAGES, _classify_tool_failure

    reason, actual_retryable = _classify_tool_failure(raw, tool_name)
    assert reason == _TOOL_FAILURE_MESSAGES[category]
    assert reason in _TOOL_FAILURE_MESSAGES.values()
    assert actual_retryable is retryable
    assert "sk-live-SECRET-42" not in reason
    assert "MIRUKU_" not in reason
    assert "C:\\" not in reason
    if raw:
        assert raw not in reason


def test_url_query_parameters_do_not_drive_classification() -> None:
    """URL 里的 timeout=/api_key= 只是参数，不能让普通失败被误报成超时/鉴权。"""
    from miruku.api.main import _TOOL_FAILURE_MESSAGES, _classify_tool_failure

    raw = "RuntimeError: request failed for https://api.example.invalid/v1?api_key=sk-live-SECRET-42&timeout=5"
    reason, retryable = _classify_tool_failure(raw, "web_search")
    assert reason == _TOOL_FAILURE_MESSAGES["generic"]
    assert retryable is True

    # 异常类型是鉴权，正文 URL 里带 timeout 参数也不能改判成超时。
    auth_raw = "RuntimeError: AuthenticationError: Error code 401 https://api.example.invalid/v1?timeout=5"
    reason, retryable = _classify_tool_failure(auth_raw, "web_search")
    assert reason == _TOOL_FAILURE_MESSAGES["auth"]
    assert retryable is False


# ---------------------------------------------------------------------------
# SSE：真 ChatService.stream、mock 路径、成功、未知工具、异常与返回失败
# ---------------------------------------------------------------------------


def test_real_stream_forwards_same_record_and_sse_maps_returned_error(api, monkeypatch) -> None:
    """非 mock：ChatService.stream 原样 yield loop 的 record；SSE 只给映射文案。"""
    secret = "sk-live-TOPSECRET-9f3a"
    raw_error = f"B站检索暂时不可用 api_key={secret} https://api.bilibili.invalid/search?token={secret} C:\\internal\\secret.py"
    payload = {"ok": False, "error": raw_error, "keyword": "测试", "search_url": "https://search.bilibili.com/all?keyword=test"}
    calls: list[dict[str, Any]] = []

    def handler(**kwargs):
        calls.append(kwargs)
        return payload

    tools = _tools(handler, "bilibili_search")
    ctx = _fake_ctx(tools)
    service = _ObservingService(
        ctx, tools,
        ScriptedBackend([_tool_call("bilibili_search", {"keyword": "测试"}), {"content": "暂时没搜到，给你搜索链接。"}]),
    )
    monkeypatch.setattr(api, "_ctx", ctx)
    monkeypatch.setattr(api, "_service", service)

    response = TestClient(api.app).post(
        "/chat/stream", json={"message": "找视频", "session_id": "returned-failure"},
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    tool_end = _payload(events, "tool_end")

    # 服务端 record：同一对象穿过 loop → ChatService.stream → done.tool_calls，原始错误持久保留。
    observed_record = _payload(service.observed, "tool_end")
    observed_done = _payload(service.observed, "done")
    assert isinstance(observed_record, ToolCallRecord)
    assert observed_record is observed_done.tool_calls[0]
    assert observed_record.ok is False
    assert observed_record.error == raw_error
    assert calls == [{"keyword": "测试"}]

    # 浏览器侧：原有字段保留，新增 reason/retryable 都是安全值，原始错误绝不出现。
    assert tool_end["name"] == "bilibili_search"
    assert tool_end["ok"] is False
    assert isinstance(tool_end["ms"], int)
    assert tool_end["reason"] == api._TOOL_FAILURE_MESSAGES["bilibili_unavailable"]
    assert tool_end["retryable"] is True
    assert "B站检索暂时不可用" in tool_end["reason"] and "搜索链接" in tool_end["reason"]
    assert secret not in response.text
    assert raw_error not in response.text
    assert "api_key" not in response.text and "token=" not in response.text
    assert "https://" not in response.text and "C:\\" not in response.text
    assert "internal\\secret.py" not in response.text
    assert _payload(events, "message") == {"text": "暂时没搜到，给你搜索链接。"}
    assert _payload(events, "done")["stop_reason"] == "assistant"


def test_sse_exception_is_useful_and_sanitized(api, monkeypatch) -> None:
    """handler 抛异常：SSE 归类为超时且可重试，不泄露 URL 查询参数、密钥、路径或堆栈。"""
    secret = "sk-live-EXC-SECRET-77"
    raw = f"GET https://api.example.invalid/v1/query?api_key={secret}&token={secret} failed; C:\\Users\\test\\secret.py"

    def boom(**_):
        raise TimeoutError(raw)

    tools = _tools(boom, "web_search")
    ctx = _fake_ctx(tools)
    service = _ObservingService(
        ctx, tools, ScriptedBackend([_tool_call("web_search", {"q": "x"}), {"content": "稍后再试"}]),
    )
    monkeypatch.setattr(api, "_ctx", ctx)
    monkeypatch.setattr(api, "_service", service)

    response = TestClient(api.app).post(
        "/chat/stream", json={"message": "查", "session_id": "exception-failure"},
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    tool_end = _payload(events, "tool_end")
    assert tool_end["ok"] is False
    assert tool_end["reason"] == api._TOOL_FAILURE_MESSAGES["timeout"]
    assert tool_end["retryable"] is True
    assert "超时" in tool_end["reason"] and "重试" in tool_end["reason"]
    assert secret not in response.text
    assert "api_key" not in response.text and "api.example.invalid" not in response.text
    assert "C:\\" not in response.text and "secret.py" not in response.text
    assert "Traceback" not in response.text and "TimeoutError" not in response.text
    # 原始异常文本只在服务端 record 中，供日志/排查。
    record = _payload(service.observed, "tool_end")
    assert isinstance(record, ToolCallRecord) and record.ok is False
    assert secret in (record.error or "") and "C:\\Users" in (record.error or "")


def test_sse_success_keeps_legacy_fields_without_failure_keys(api, monkeypatch) -> None:
    """成功：tool_end 仍是 name/ok/ms 三键；warning 等附注不产生失败字段。"""
    payload = {
        "ok": True,
        "value": 7,
        "warning": "非致命 warning",
        "verify_error": "TimeoutError: sk-live-WARN-SECRET",
        "found": False,
    }
    tools = _tools(lambda **_: payload)
    ctx = _fake_ctx(tools)
    service = _ObservingService(
        ctx, tools, ScriptedBackend([_tool_call(), {"content": "成功"}]),
    )
    monkeypatch.setattr(api, "_ctx", ctx)
    monkeypatch.setattr(api, "_service", service)

    response = TestClient(api.app).post(
        "/chat/stream", json={"message": "x", "session_id": "success"},
    )
    assert response.status_code == 200
    tool_end = _payload(_parse_sse(response.text), "tool_end")
    assert set(tool_end) == {"name", "ok", "ms"}
    assert tool_end["name"] == "dummy" and tool_end["ok"] is True
    assert isinstance(tool_end["ms"], int)
    assert "reason" not in tool_end and "retryable" not in tool_end
    assert "sk-live-WARN-SECRET" not in response.text
    record = _payload(service.observed, "tool_end")
    assert record.ok is True and record.error is None


def test_sse_unknown_tool_is_false_and_not_retryable(api, monkeypatch) -> None:
    """未知工具：record 仍保留原始原因，SSE 给固定 reason / retryable=false。"""
    tools: dict[str, Tool] = {}
    ctx = _fake_ctx(tools)
    service = _ObservingService(
        ctx, tools, ScriptedBackend([_tool_call("definitely_missing_tool"), {"content": "没有这个工具"}]),
    )
    monkeypatch.setattr(api, "_ctx", ctx)
    monkeypatch.setattr(api, "_service", service)

    response = TestClient(api.app).post(
        "/chat/stream", json={"message": "x", "session_id": "unknown-tool"},
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    tool_end = _payload(events, "tool_end")
    assert tool_end["name"] == "definitely_missing_tool" and tool_end["ok"] is False
    assert tool_end["reason"] == api._TOOL_FAILURE_MESSAGES["unknown_tool"]
    assert tool_end["retryable"] is False
    assert "未知工具: definitely_missing_tool" not in response.text
    record = _payload(service.observed, "tool_end")
    assert record.error == "未知工具: definitely_missing_tool"
    assert _payload(events, "message") == {"text": "没有这个工具"}


def test_mock_stream_also_sanitizes_tool_failure(api, monkeypatch) -> None:
    """mock 路径同样走新映射：配置类失败不可重试，且不泄露环境变量名。"""
    tools = _tools(lambda **_: {"ok": False, "error": "写入未启用（MIRUKU_DIVINGFISH_ENABLE_WRITE=false）"})
    ctx = _fake_ctx(tools)
    backend = ScriptedBackend([_tool_call(), {"content": "（mock）收尾"}])
    monkeypatch.setattr(api, "_ctx", ctx)
    monkeypatch.setattr(api, "_backend", lambda _settings, _mock: backend)

    response = TestClient(api.app).post(
        "/chat/stream", json={"message": "x", "mock": True},
    )
    assert response.status_code == 200
    events = _parse_sse(response.text)
    tool_end = _payload(events, "tool_end")
    assert tool_end["ok"] is False
    assert tool_end["reason"] == api._TOOL_FAILURE_MESSAGES["config"]
    assert tool_end["retryable"] is False
    assert "MIRUKU_" not in response.text and "ENABLE_WRITE" not in response.text
    assert "配置" in tool_end["reason"]
    assert _payload(events, "message") == {"text": "（mock）收尾"}
    assert "tool_start" in [name for name, _ in events]
