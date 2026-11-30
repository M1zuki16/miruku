"""会话寿命：条数上限、LRU 淘汰、TTL 与 reset 接线。

早期 `_sessions` 没有 TTL 也没有上限：前端每次「新对话」都生成新 UUID，旧会话永不释放，
实测 201 个会话全部留着，`reset()` 也没接到 API 与 UI。
"""

from __future__ import annotations

import time

from miruku.config import Settings
from miruku.service import ChatService, Session


def _service(**kwargs) -> ChatService:
    """造一个 mock 模式的 ChatService，可覆盖上限与 TTL。"""
    return ChatService(settings=Settings(_env_file=None, mock=True), **kwargs)


def test_session_table_is_capped() -> None:
    """会话表有上限，超出按 LRU 淘汰，长跑不会一直涨。"""
    svc = _service(max_sessions=5)
    for i in range(20):
        svc._session(f"s{i}")
    assert svc.session_count == 5, "会话表没有上限，长跑会一直涨"
    # 留下的是最近用的 5 个
    assert {k for k in svc._sessions} == {f"s{i}" for i in range(15, 20)}


def test_lru_eviction_skips_busy_session() -> None:
    """正在使用的会话不被淘汰，宁可多留一个。"""
    svc = _service(max_sessions=2)
    busy = svc._session_lock("busy")
    busy.acquire()
    try:
        svc._session("busy")
        svc._session("idle")
        svc._session("new")            # 触发淘汰：busy 正在跑，只能淘汰 idle
        assert "busy" in svc._sessions
        assert "idle" not in svc._sessions
    finally:
        busy.release()


def test_expired_sessions_are_purged() -> None:
    """超过 TTL 的会话被清掉，新会话保留。"""
    svc = _service(session_ttl=60)
    old = svc._session("old")
    old.last_used = time.monotonic() - 120      # 假装两分钟没用
    svc._session("fresh")
    assert "old" not in svc._sessions
    assert "fresh" in svc._sessions


def test_reset_clears_session_and_lock() -> None:
    """reset 同时清会话与锁，避免锁表残留。"""
    svc = _service()
    svc._session("a")
    svc._session("b")
    svc.reset("a")
    assert svc.session_count == 1 and "a" not in svc._sessions
    assert "a" not in svc._session_locks


def test_session_objects_are_isolated() -> None:
    """新会话的 messages 是空列表，不复用旧对象。"""
    svc = _service()
    first = svc._session("a")
    first.messages.append({"role": "user", "content": "只属于 a"})
    other = svc._session("b")
    assert other.messages == []
    assert isinstance(other, Session)


def test_reset_endpoint_clears_server_side() -> None:
    """/session/reset 真的清掉服务端会话。"""
    from fastapi.testclient import TestClient

    from miruku.api import main as api

    ctx = api.get_ctx()
    api._service = ChatService(ctx=ctx, settings=Settings(_env_file=None, mock=True))
    try:
        client = TestClient(api.app)
        api._service._session("keep-me").messages.append({"role": "user", "content": "x"})
        r = client.post("/session/reset", json={"session_id": "keep-me"})
        assert r.status_code == 200 and r.json()["ok"] is True
        assert api._service.session_count == 0
    finally:
        api._service = None


def test_health_exposes_active_sessions() -> None:
    """健康检查报出活跃会话数。"""
    from fastapi.testclient import TestClient

    from miruku.api import main as api

    api._service = ChatService(ctx=api.get_ctx(), settings=Settings(_env_file=None, mock=True))
    try:
        api._service._session("one")
        body = TestClient(api.app).get("/health").json()
        assert body["active_sessions"] == 1
    finally:
        api._service = None
