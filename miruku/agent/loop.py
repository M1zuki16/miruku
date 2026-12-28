"""tool-calling 循环：让模型选工具、跑工具、把结果回给模型，直到出文本或到轮数上限。

保证：每次工具调用都留一条 `ToolCallRecord`（名称、参数、耗时、结果摘要），
日志与评测只看这一份记录，不另做一份。
不负责：不拼 SQL、不算数字、不裁上下文。数字来自 `miruku/domain/`，裁剪在
`miruku/service.py`；分层见 `docs/architecture.md §2`，链路见 §4。

边界：
- 单轮最多 `max_steps` 步（默认 6，对应 `MIRUKU_LLM_MAX_STEPS`）。到上限后补一次
  「不要再调工具」的系统消息，只取文本；`stop_reason` 记 `max_steps`。
- 工具抛异常、工具名不存在都不中断整轮：错误写成一条 tool 消息交回模型，由它解释。
- 上游回空 `content` 时按空串记入，不补占位话术：补一句「我看看」会掩盖「模型什么都没说」。
- 401 / 403 归 `auth`，429 归 `rate_limit`，超时归 `timeout`，连不上归 `network`（见 `LLMError`）。
- `MOCK=1` 时用 `ScriptedBackend`，全程不联网。
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .tools import Tool


@dataclass
class ToolCallRecord:
    name: str
    arguments: dict[str, Any]
    ok: bool
    duration_ms: int
    result_summary: str = ""
    error: str | None = None


class LLMError(RuntimeError):
    """上游模型调用失败，只带类别，不带异常原文。

    为什么只留类别：OpenAI SDK 的异常原文里有 `api key ****1234`、`request_id`，
    日志和前端都不能收；而用户真正要判断的只有「改 key、等一会、还是查网络」，
    这由类别就够。所以对外给 `kind` + `status`，接口层再翻成 `code` / `hint`。

    取值：`no_key` / `auth` / `rate_limit` / `timeout` / `network` / `server` /
    `bad_request` / `http` / `unknown`。`docs/architecture.md §4.2` 只列了前五个常见项，
    其余是兜底；判断以本类的 `kind` 为准。
    """

    def __init__(self, kind: str, status: int | None = None) -> None:
        self.kind = kind
        self.status = status
        super().__init__(f"LLMError(kind={kind}, status={status})")

    @property
    def retryable(self) -> bool:
        """重试是否有意义：`auth` / `no_key` 要用户改配置，重试只会再失败一次。"""
        return self.kind in {"rate_limit", "timeout", "network", "server", "unknown"}


def classify_llm_error(exc: BaseException) -> LLMError:
    """把 OpenAI SDK 异常映射成 `LLMError`。不读、不保留 `exc` 原文，认不出的归 `unknown`。"""
    status = getattr(exc, "status_code", None)
    try:
        import openai
    except ImportError:  # pragma: no cover - openai 是必装依赖，这里只做兜底
        return LLMError("unknown", status)
    if isinstance(exc, openai.AuthenticationError):
        return LLMError("auth", status or 401)
    permission_denied = getattr(openai, "PermissionDeniedError", None)
    if permission_denied is not None and isinstance(exc, permission_denied):
        return LLMError("auth", status or 403)
    if isinstance(exc, openai.RateLimitError):
        return LLMError("rate_limit", status or 429)
    if isinstance(exc, openai.APITimeoutError):
        return LLMError("timeout", status)
    if isinstance(exc, openai.APIConnectionError):
        return LLMError("network", status)
    if isinstance(exc, openai.BadRequestError):
        return LLMError("bad_request", status or 400)
    if isinstance(exc, openai.APIStatusError):
        return LLMError("server" if (status or 500) >= 500 else "http", status)
    return LLMError("unknown", status)


@dataclass
class TurnResult:
    final_text: str
    messages: list[dict[str, Any]]
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    steps: int = 0
    stop_reason: str = "assistant"  # assistant / max_steps


class ChatBackend(Protocol):  # pragma: no cover - 接口
    name: str

    def complete(self, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]]) -> dict[str, Any]: ...


class ScriptedBackend:
    """测试与 MOCK 用：按预设脚本逐条返回；脚本用尽后回一句占位文案，不抛错。"""

    name = "scripted"

    def __init__(self, responses: Sequence[dict[str, Any]]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, Any]]] = []

    def complete(self, messages, tools):
        self.calls.append(list(messages))
        if not self._responses:
            return {"content": "（mock 脚本已用尽）", "tool_calls": []}
        return self._responses.pop(0)


class OpenAIBackend:
    """任意 OpenAI 兼容端点（DeepSeek / Qwen / Ollama / vLLM）。"""

    def __init__(self, base_url: str, api_key: str, model: str, temperature: float = 0.0, timeout: float = 60.0) -> None:
        from openai import OpenAI

        self.name = f"openai:{model}"
        self._model = model
        self._temperature = temperature
        self._client = OpenAI(base_url=base_url, api_key=api_key or "not-needed", timeout=timeout)

    def complete(self, messages, tools):
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": list(messages),
            "temperature": self._temperature,
        }
        if tools:
            kwargs["tools"] = list(tools)
            kwargs["tool_choice"] = "auto"
        try:
            resp = self._client.chat.completions.create(**kwargs)
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - 统一分类，原文不外泄
            raise classify_llm_error(exc) from None
        choice = resp.choices[0].message
        tool_calls = []
        for tc in (choice.tool_calls or []):
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                # 参数不是合法 JSON 时给空字典继续跑：整轮作废比少一个参数更难查
                args = {}
            tool_calls.append({"id": tc.id, "name": tc.function.name, "arguments": args})
        usage = {}
        if resp.usage:
            usage = {"prompt_tokens": resp.usage.prompt_tokens, "completion_tokens": resp.usage.completion_tokens}
        return {"content": choice.content or "", "tool_calls": tool_calls, "usage": usage}


#: 收尾请求附带的系统消息：只让模型把已有信息说清楚。
_MAX_STEPS_INSTRUCTION = "已达到工具调用轮数上限，请用现有信息作答，不要继续调用工具。"

#: 收尾那轮模型仍然什么都没说时的兜底。
#: 这不是「占位话术」：正常路径里模型空回答仍按空串记（见上一段 docstring），
#: 这里接管的是**我们自己制造的边界**——轮数上限是我们掐的，空着交给用户等于整轮白跑：
#: 前端会显示「（空回答）」、CLI 会打印空行，用户看不出发生了什么。
_MAX_STEPS_FALLBACK = (
    "（工具调用轮数已到上限，这次没能整理出完整回答。"
    "可以把问题拆成两步再问，或直接说明要查的曲名 / 定数。）"
)


def _finish_after_max_steps(backend: ChatBackend, messages: list[dict[str, Any]]) -> str:
    """轮数上限的收尾：不再给工具，只要一段文本；空文本用一句可读的兜底。

    必须在协议层把工具去掉（`complete(..., [])`），而不是只在系统消息里写「请勿调用」：
    后者挡不住模型继续返回 tool_calls，而那条回复的 `content` 是空串，
    于是「收尾」变成一条空消息（实测复现：`final_text=''`）。
    """
    messages.append({"role": "system", "content": _MAX_STEPS_INSTRUCTION})
    reply = backend.complete(messages, [])
    text = reply.get("content") or ""
    if not text.strip():
        text = _MAX_STEPS_FALLBACK
    messages.append({"role": "assistant", "content": text})
    return text


def _summarize(result: dict[str, Any], limit: int = 240) -> str:
    """把工具返回压成一条记录用的摘要；模型拿到的仍是完整 JSON。

    240 字符是 `docs/architecture.md §4.1` 的长度：日志与评测只需要足够辨认「哪类返回、
    大致规模」，整段留着既占空间又没人读完。超长只截不给省略号以外的加工。
    """
    try:
        text = json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError):
        # 返回值里可能有不可序列化对象（如 sqlite3.Row）：退化成正文字符串，摘要不能抛错
        text = str(result)
    return text[:limit] + ("…" if len(text) > limit else "")


def run_turn_stream(
    backend: ChatBackend,
    tools: dict[str, Tool],
    messages: list[dict[str, Any]],
    *,
    max_steps: int = 6,
):
    """与 `run_turn` 同逻辑，但逐步 yield 事件，供 SSE 使用。

    事件是 `("tool_start", name)` / `("tool_end", ToolCallRecord)` / `("message", text)` /
    `("done", TurnResult)`。名称是前端契约（`miruku/api/main.py` 按名分发、`index.html`
    按名渲染），改动要同时改两端。
    """
    tool_specs = [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
        for t in tools.values()
    ]
    records: list[ToolCallRecord] = []
    steps = 0

    while True:
        steps += 1
        reply = backend.complete(messages, tool_specs)
        calls = reply.get("tool_calls") or []
        if not calls:
            messages.append({"role": "assistant", "content": reply.get("content", "")})
            yield ("message", reply.get("content", ""))
            yield ("done", TurnResult(
                final_text=reply.get("content", ""), messages=messages,
                tool_calls=records, steps=steps, stop_reason="assistant",
            ))
            return

        messages.append({
            "role": "assistant",
            "content": reply.get("content") or "",
            "tool_calls": [
                {"id": c["id"], "type": "function",
                 "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments", {}), ensure_ascii=False)}}
                for c in calls
            ],
        })

        for call in calls:
            name = call.get("name", "")
            args = call.get("arguments") or {}
            yield ("tool_start", name)
            started = time.perf_counter()
            tool = tools.get(name)
            if tool is None:
                result: dict[str, Any] = {"error": f"未知工具: {name}"}
                ok = False
            else:
                try:
                    result = tool.handler(**args)
                    ok = True
                except Exception as exc:  # noqa: BLE001
                    result = {"error": f"{type(exc).__name__}: {exc}"}
                    ok = False
            duration = int((time.perf_counter() - started) * 1000)
            record = ToolCallRecord(name=name, arguments=args, ok=ok, duration_ms=duration,
                                    result_summary=_summarize(result),
                                    error=None if ok else str(result.get("error")))
            records.append(record)
            yield ("tool_end", record)
            messages.append({
                "role": "tool", "tool_call_id": call.get("id", ""), "name": name,
                "content": json.dumps(result, ensure_ascii=False),
            })

        if steps >= max_steps:
            text = _finish_after_max_steps(backend, messages)
            yield ("message", text)
            yield ("done", TurnResult(
                final_text=text, messages=messages,
                tool_calls=records, steps=steps + 1, stop_reason="max_steps",
            ))
            return


def run_turn(
    backend: ChatBackend,
    tools: dict[str, Tool],
    messages: list[dict[str, Any]],
    *,
    max_steps: int = 6,
) -> TurnResult:
    """跑一轮对话：可能需要多次工具调用，结束时返回文本与完整消息列表。

    `messages` 原地追加，`TurnResult.messages` 就是同一个列表；调用方按需裁剪后回写会话。
    """
    tool_specs = [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
        for t in tools.values()
    ]
    records: list[ToolCallRecord] = []
    steps = 0

    while True:
        steps += 1
        reply = backend.complete(messages, tool_specs)
        calls = reply.get("tool_calls") or []
        if not calls:
            # 空 content 也原样追加：这一轮模型确实什么都没说，交给上层按空回答处理
            messages.append({"role": "assistant", "content": reply.get("content", "")})
            return TurnResult(
                final_text=reply.get("content", ""),
                messages=messages,
                tool_calls=records,
                steps=steps,
                stop_reason="assistant",
            )

        messages.append(
            {
                "role": "assistant",
                "content": reply.get("content") or "",
                "tool_calls": [
                    {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments", {}), ensure_ascii=False)},
                    }
                    for c in calls
                ],
            }
        )

        for call in calls:
            name = call.get("name", "")
            args = call.get("arguments") or {}
            started = time.perf_counter()
            tool = tools.get(name)
            if tool is None:
                result: dict[str, Any] = {"error": f"未知工具: {name}"}
                ok = False
            else:
                try:
                    result = tool.handler(**args)
                    ok = True
                except Exception as exc:  # noqa: BLE001 - 工具失败不应打断整轮
                    result = {"error": f"{type(exc).__name__}: {exc}"}
                    ok = False
            duration = int((time.perf_counter() - started) * 1000)
            records.append(
                ToolCallRecord(
                    name=name,
                    arguments=args,
                    ok=ok,
                    duration_ms=duration,
                    result_summary=_summarize(result),
                    error=None if ok else str(result.get("error")),
                )
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", ""),
                    "name": name,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

        if steps >= max_steps:
            text = _finish_after_max_steps(backend, messages)
            return TurnResult(
                final_text=text,
                messages=messages,
                tool_calls=records,
                steps=steps + 1,
                stop_reason="max_steps",
            )
