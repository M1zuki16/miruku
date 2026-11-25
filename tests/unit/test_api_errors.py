"""失败分类：401 / 429 / 500 / 超时 / 无 key 各有自己的 code 与 hint，日志里不留密钥。

修前五类失败共用一句文案、日志只有异常类名，用户无从判断该改 key、该等还是该查网络。
"""

from __future__ import annotations

from pathlib import Path

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from miruku.agent.loop import LLMError, classify_llm_error
from miruku.config import Settings

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少数据集（先跑 uv run python scripts/bootstrap_data.py）"
)

_REQUEST = httpx.Request("POST", "https://example.invalid/v1/chat/completions")


def _status_error(cls, code: int):
    """造一个带状态码的上游异常，消息里故意塞密钥片段与 request_id，用来确认它们不会外泄。"""
    response = httpx.Response(code, request=_REQUEST)
    return cls(f"upstream {code} api key ****1234 request_id=abc", response=response, body=None)


@pytest.mark.parametrize(
    ("exc", "kind", "status"),
    [
        (_status_error(openai.AuthenticationError, 401), "auth", 401),
        (_status_error(openai.RateLimitError, 429), "rate_limit", 429),
        (_status_error(openai.InternalServerError, 500), "server", 500),
        (openai.APITimeoutError(request=_REQUEST), "timeout", None),
        (openai.APIConnectionError(request=_REQUEST), "network", None),
    ],
)
def test_classify_openai_exceptions(exc, kind, status) -> None:
    """上游异常按状态码归类；返回文本里不得出现密钥片段与 request_id。"""
    wrapped = classify_llm_error(exc)
    assert (wrapped.kind, wrapped.status) == (kind, status)
    # 原文里的 key/request_id 不能留在异常字符串里
    text = str(wrapped)
    assert "****1234" not in text and "request_id" not in text


@pytest.fixture()
def client():
    from miruku.api.main import app, set_ctx
    from miruku.app import build_context
    from miruku.config import Settings as S

    settings = S(
        db_path=Path(__file__).resolve().parents[2] / "data" / "miruku.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    ctx = build_context(settings)
    set_ctx(ctx)
    yield TestClient(app)
    ctx.close()
    set_ctx(None)


class _KindBackend:
    """直接抛指定类别的 LLMError（分类映射本身由上面的参数化用例覆盖）。"""

    def __init__(self, kind: str, status: int | None) -> None:
        self.name = "boom"
        self._kind = kind
        self._status = status

    def complete(self, messages, tools):
        raise LLMError(self._kind, self._status)


def test_chat_returns_code_for_auth_error(client, caplog) -> None:
    """鉴权失败给 code=auth、不可重试，hint 指明改哪个环境变量；日志同样不留片段。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _KindBackend("auth", 401))
    try:
        with caplog.at_level("ERROR", logger="miruku.api"):
            r = client.post("/chat", json={"message": "x", "session_id": "err-auth"})
        assert r.status_code == 503
        body = r.json()
        assert body["code"] == "auth"
        assert body["retryable"] is False
        assert "鉴权失败" in body["hint"] and "MIRUKU_LLM_API_KEY" in body["hint"]
        # 日志只记类别，不泄原文
        log_text = caplog.text
        assert "kind=auth" in log_text and "status=401" in log_text
        assert "****" not in log_text and "request_id" not in log_text
    finally:
        api._service = None


def test_chat_stream_returns_code_for_rate_limit(client) -> None:
    """限流在 SSE 里给 code=rate_limit 并标可重试。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _KindBackend("rate_limit", 429))
    try:
        r = client.post("/chat/stream", json={"message": "x", "session_id": "err-rl"})
        assert r.status_code == 200
        assert '"code": "rate_limit"' in r.text
        assert '"retryable": true' in r.text
    finally:
        api._service = None


def test_no_key_fails_fast_without_calling_upstream(client) -> None:
    """没配 key 时直接回 no_key，不去吃一次上游超时或 401。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    no_key = Settings(_env_file=None, llm_api_key="")
    api._service = ChatService(settings=no_key, ctx=api.get_ctx())
    try:
        r = client.post("/chat", json={"message": "x", "session_id": "err-nokey"})
        assert r.status_code == 503
        assert r.json()["code"] == "no_key"
        assert r.json()["retryable"] is False
    finally:
        api._service = None


def test_health_exposes_version_and_started_at(client) -> None:
    """健康检查带出启动时间与最近一次上游错误，能分辨「新进程」与「旧错误」。"""
    import miruku

    body = client.get("/health").json()
    assert body["app_version"] == miruku.__version__
    assert body["started_at"]
    assert "llm_key_present" in body
    assert body["llm_last_error"] is None or "kind" in body["llm_last_error"]


def test_health_records_last_llm_error(client) -> None:
    """最近一次上游错误留下 kind 与 status，排查时能对时间线。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._last_llm_error = None
    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _KindBackend("auth", 401))
    try:
        client.post("/chat", json={"message": "x", "session_id": "err-record"})
        last = client.get("/health").json()["llm_last_error"]
        assert last and last["kind"] == "auth" and last["status"] == 401
    finally:
        api._service = None
        api._last_llm_error = None
