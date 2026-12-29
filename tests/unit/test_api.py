"""HTTP 层：路由形状、口令保护、SSE 事件与错误文案。

用 TestClient 加注入上下文，不联网；库是临时文件，不碰 `data/miruku.db`。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from miruku.config import Settings

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少数据集（先跑 uv run python scripts/bootstrap_data.py）"
)


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from miruku.api.main import app, set_ctx
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path_factory.mktemp("api") / "miruku.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    ctx = build_context(settings)
    set_ctx(ctx)
    yield TestClient(app)
    ctx.close()
    set_ctx(None)


def test_index_serves_web_ui(client) -> None:
    """首页自带前端约定：4,000 字上限、字数统计、清空按钮、纸本默认主题与显式深色覆盖。"""
    r = client.get("/")
    assert r.status_code == 200
    # 单文件前端会被直接改写；首页禁止缓存，避免浏览器继续展示旧 DOM。
    assert "no-store" in r.headers.get("cache-control", "")
    assert r.headers.get("pragma") == "no-cache"
    assert "咪璐库" in r.text and "/chat/stream" in r.text
    # 输入框增强：字数上限/计数、清空、草稿恢复
    assert 'maxlength="4000"' in r.text
    assert 'id="charCount"' in r.text
    assert 'id="clearInput"' in r.text
    assert "miruku.draft" in r.text
    assert ".inputWrap textarea:focus-visible{outline:none}" in r.text
    # 纸本浅色是默认主题；深色只在用户切换后由 `html[data-theme="dark"]` 覆盖。
    # 主题由首屏内联脚本在样式生效前写入 data-theme，避免先闪一帧默认皮肤。
    assert "--paper:#f2f1ec;" in r.text
    assert "color-scheme:light;" in r.text
    assert 'html[data-theme="dark"]{' in r.text
    assert '--paper:#071529;' in r.text


def test_health(client, full_local_dataset) -> None:
    """健康检查报出曲库规模；数字不符说明选错了数据集。"""
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["songs"] == 1817


def test_version(client) -> None:
    """版本接口给出国服版本名与数据集版本，客户端可据此核对。"""
    body = client.get("/version").json()
    assert body["region_version"].startswith("国服")
    assert body["data_version"] == "MAGiCAL"


def test_version_matches_package_version(client) -> None:
    """`/version` 的 app_version 必须等于包版本，避免两处各写一个版本号。"""
    import importlib.metadata

    import miruku

    body = client.get("/version").json()
    assert body["app_version"] == miruku.__version__
    try:
        dist_version = importlib.metadata.version("miruku")
    except importlib.metadata.PackageNotFoundError:  # 未安装的纯源码树只校验进程内版本
        return
    assert dist_version == miruku.__version__


def test_status_unbound(client) -> None:
    """未绑定时 status 回 bound=false，不报错。"""
    body = client.get("/status").json()
    assert body["bound"] is False


def test_status_reports_snapshot_even_without_binding(client) -> None:
    """绑定与成绩快照分开报：没有 bindings 行时也要说明「我的 B50」能不能用。

    只跑过 `scripts/df_sync.py` 的人没有绑定记录，但成绩快照是有的；
    只回 `bound=false` 会让人以为自己没同步过（`miruku status` 用同一套字段）。
    """
    body = client.get("/status").json()
    snapshot = body["snapshot"]
    assert set(snapshot) == {"available", "fetched_at", "rating", "record_count"}
    assert isinstance(snapshot["available"], bool)
    assert isinstance(snapshot["record_count"], int)


def test_bind_and_status(client) -> None:
    """绑定后接口只回脱敏 QQ 与指纹，明文 QQ 不出网关。"""
    r = client.post("/bind", json={"qq": "10000", "token": "dummy"})
    assert r.status_code == 200 and r.json()["ok"] is True
    # 响应与 /status 只回脱敏 QQ，不回明文、也不回明文 token
    assert r.json()["qq_masked"] == "10****00"
    assert "qq" not in r.json()
    body = client.get("/status").json()
    assert body["bound"] is True
    assert body["binding"]["qq_masked"] == "10****00"
    assert "qq" not in body["binding"]
    assert body["binding"]["token_fp"] == r.json()["token_fp"]


def test_status_never_returns_plaintext_qq(client) -> None:
    """库里存了完整 QQ，接口也必须脱敏返回。"""
    client.post("/bind", json={"qq": "13800138000", "token": "dummy"})
    text = client.get("/status").text
    assert "13800138000" not in text
    assert "13****00" in text


def test_bind_rejects_bad_qq(client) -> None:
    """非数字 QQ 返回 400，不写库。"""
    r = client.post("/bind", json={"qq": "abc"})
    assert r.status_code == 400


def test_optional_api_token(monkeypatch, client) -> None:
    """配了 MIRUKU_API_TOKEN 后写接口必须带口令，只读接口仍放行。"""
    monkeypatch.setenv("MIRUKU_API_TOKEN", "s3cret")
    assert client.get("/health").status_code == 200
    assert client.post("/chat", json={"message": "x", "mock": True}).status_code == 401
    ok = client.post("/chat", json={"message": "x", "mock": True}, headers={"X-API-Token": "s3cret"})
    assert ok.status_code == 200
    assert client.get("/status").status_code == 401


def test_routes_vs_protected_paths_consistent() -> None:
    """路由表与 _PROTECTED_PATHS 必须一一对应：新增端点忘加口令会在这里失败。"""
    from miruku.api.main import _PROTECTED_PATHS, app

    public = {
        "/", "/favicon.ico", "/health", "/version",
        "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc",
    }
    routes = {route.path for route in app.routes if getattr(route, "methods", None)}
    assert routes - public == set(_PROTECTED_PATHS)


def test_wrong_token_is_401(monkeypatch, client) -> None:
    """口令非空但不匹配必须 401，比较走恒定时间，不泄露前缀。"""
    monkeypatch.setenv("MIRUKU_API_TOKEN", "s3cret")
    r = client.post("/chat", json={"message": "x", "mock": True}, headers={"X-API-Token": "wrong"})
    assert r.status_code == 401
    assert "未授权" in r.json()["detail"]


def test_protected_endpoints_require_token(monkeypatch, client) -> None:
    """要口令的端点无口令一律 401；/health 与 /version 保持公开。"""
    monkeypatch.setenv("MIRUKU_API_TOKEN", "s3cret")
    assert client.post("/bind", json={"qq": "10000", "token": "dummy"}).status_code == 401
    assert client.post("/chat/stream", json={"message": "x", "mock": True}).status_code == 401
    assert client.get("/status").status_code == 401
    assert client.get("/health").status_code == 200
    assert client.get("/version").status_code == 200


def test_backend_without_key_raises_503() -> None:
    """没配 KEY 直接 503，文案点名缺哪个环境变量。"""
    from fastapi import HTTPException

    from miruku.api.main import _backend
    from miruku.config import Settings

    settings = Settings(mock=False, llm_api_key="")
    with pytest.raises(HTTPException) as ei:
        _backend(settings, False)
    assert ei.value.status_code == 503
    assert "MIRUKU_LLM_API_KEY" in ei.value.detail


def test_chat_503_body_does_not_leak(client) -> None:
    """上游异常只回通用文案：原文、密钥末 4 位、request_id 都不许出现在响应里。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _BoomBackend())
    try:
        r = client.post("/chat", json={"message": "x", "session_id": "e2"})
        assert r.status_code == 503
        assert r.json()["detail"] == "服务暂时不可用，请稍后重试"
        assert "Error code" not in r.text and "api key" not in r.text and "request_id" not in r.text
    finally:
        api._service = None


def test_chat_mock(client) -> None:
    """mock 分支能回一句，说明装配链路是通的。"""
    r = client.post("/chat", json={"message": "你好", "mock": True})
    assert r.status_code == 200
    assert "mock" in r.json()["reply"]


def test_chat_stream_sse(client) -> None:
    """SSE 至少产出 message 与 done 两种事件，content-type 为 event-stream。"""
    r = client.post("/chat/stream", json={"message": "你好", "mock": True})
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    events = [line[7:] for line in r.text.splitlines() if line.startswith("event: ")]
    assert "message" in events and "done" in events
    # data 行必须能解析成 JSON：前端靠 payload 取 code/hint，拼错就只剩白屏
    for line in r.text.splitlines():
        if line.startswith("data: "):
            json.loads(line[6:])

class _EchoBackend:
    name = "echo"

    def complete(self, messages, tools):
        users = [m.get("content", "") for m in messages if m.get("role") == "user"]
        return {"content": "|".join(users), "tool_calls": []}


class _BoomBackend:
    name = "boom"

    def complete(self, messages, tools):
        raise RuntimeError("AuthenticationError: Error code 401 api key ****1234 request_id=abc")


def test_api_multi_turn_same_session(client) -> None:
    """同一 session_id 的多轮请求共享上下文；换 session 不串。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _EchoBackend())
    try:
        client.post("/chat", json={"message": "A", "session_id": "s1"})
        r2 = client.post("/chat", json={"message": "B", "session_id": "s1"})
        assert "A|B" in r2.json()["reply"]
        # 换 session 后不继承上文：回复里只有本轮内容
        r3 = client.post("/chat", json={"message": "C", "session_id": "s2"})
        assert r3.json()["reply"] == "C"
    finally:
        api._service = None


def test_sse_error_does_not_leak(client) -> None:
    """SSE 出错也只回通用文案，不把上游报文透出去。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _BoomBackend())
    try:
        r = client.post("/chat/stream", json={"message": "x", "session_id": "e1"})
        assert r.status_code == 200
        assert "服务暂时不可用" in r.text
        assert "Error code" not in r.text and "api key" not in r.text and "request_id" not in r.text
    finally:
        api._service = None


def test_empty_message_returns_chinese_400(client) -> None:
    """空消息返回 400 与中文说明，不落到上游。"""
    r = client.post("/chat", json={"message": ""})
    assert r.status_code == 400
    assert "输入不合法" in r.text

def test_sse_success_streams_message(client) -> None:
    """SSE 正常路径必须真的逐条产出事件：把函数对象当迭代器会在这里暴露。"""
    from miruku.api import main as api
    from miruku.service import ChatService

    api._service = ChatService(ctx=api.get_ctx(), backend_factory=lambda s: _EchoBackend())
    try:
        r = client.post("/chat/stream", json={"message": "hello", "session_id": "ok1"})
        assert r.status_code == 200
        assert "event: message" in r.text
        assert "hello" in r.text
        assert "event: done" in r.text
        assert "upstream_error" not in r.text
    finally:
        api._service = None

def test_invalid_region_returns_400(client) -> None:
    """非法 region 返回 400，不做静默回落。"""
    r = client.post("/chat/stream", json={"message": "x", "region": "mars"})
    assert r.status_code == 400
    assert "输入不合法" in r.text

def test_version_exposes_cn_versions(client, full_local_dataset) -> None:
    """版本接口带出国服收录规模与版本名，供模型引用而不是自己猜。"""
    body = client.get("/version").json()
    assert body["cn_songs"] > 1200
    versions = {v["version"] for v in body["cn_versions"]}
    assert "舞萌DX" in versions


def test_startup_fails_fast_on_bad_config(monkeypatch) -> None:
    """配置写错时服务必须**起不来**，而不是起来了但每个请求回 500。

    以前 `get_ctx()` 是懒加载：`MIRUKU_LLM_TIMEOUT=abc` 会通过启动，第一次请求才炸，
    回给页面的是光秃秃的 `Internal Server Error`，`start.ps1` 还照样打开浏览器。
    """
    from fastapi.testclient import TestClient

    from miruku.api.main import app

    monkeypatch.setenv("MIRUKU_LLM_TIMEOUT", "abc")
    with pytest.raises(RuntimeError) as err, TestClient(app):
        pass
    message = str(err.value)
    assert "MIRUKU_LLM_TIMEOUT" in message
    assert "服务未启动" in message
