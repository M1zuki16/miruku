"""鉴权兜底、日志脱敏与快照归属的回归（2026-12-05）。

覆盖的几类缺陷：旧快照没回填 subject，第二 owner 一出现本人就不可用；无请求者身份且
未配口令时，非回环访问必须 403；song_detail 的别名出口曾一次吐 8 条。
"""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from miruku.config import Settings
from miruku.store import divingfish as df

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

needs_dataset = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少 data/raw/dxdata_v1_site.json（先跑 uv run python scripts/bootstrap_data.py）"
)


def _conn() -> sqlite3.Connection:
    """带完整 schema 的内存库。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    df.init_schema(conn)
    return conn


def _payload(username: str, rating: int) -> dict:
    """造一份水鱼成绩载荷。"""
    return {"username": username, "rating": rating,
            "records": [{"song_id": 1, "title": "T", "type": "DX", "level_index": 3,
                         "level": "13", "level_label": "Master", "achievements": 99.0,
                         "ra": rating, "ds": 13.0, "fc": "", "fs": ""}]}


# --------------------------------------------------------------- 旧快照回填

def test_backfill_marks_single_owner_rows() -> None:
    """单 owner 库回填 subject：把历史行的空主体标成当前主体。"""
    conn = _conn()
    df.add_player_snapshot(conn, "only_one", _payload("only_one", 14682))
    assert conn.execute("SELECT subject FROM df_player_snapshot").fetchone()[0] == ""
    n = df.backfill_snapshot_subject(conn, "ref:self")
    assert n == 1
    assert conn.execute("SELECT subject FROM df_player_snapshot").fetchone()[0] == "ref:self"


def test_backfill_is_idempotent() -> None:
    """第二次回填返回 0。"""
    conn = _conn()
    df.add_player_snapshot(conn, "only_one", _payload("only_one", 14682))
    assert df.backfill_snapshot_subject(conn, "ref:self") == 1
    assert df.backfill_snapshot_subject(conn, "ref:self") == 0


def test_backfill_refuses_multi_owner_db() -> None:
    """多 owner 的库绝不替任何人认领成绩。"""
    conn = _conn()
    df.add_player_snapshot(conn, "user_a", _payload("user_a", 10000))
    df.add_player_snapshot(conn, "user_b", _payload("user_b", 20000))
    assert df.backfill_snapshot_subject(conn, "ref:a") == 0
    assert {r[0] for r in conn.execute("SELECT subject FROM df_player_snapshot")} == {""}


def test_backfill_skips_when_some_rows_already_marked() -> None:
    """已有行标过主体就整体跳过，避免同一库出现两种归属。"""
    conn = _conn()
    df.add_player_snapshot(conn, "only_one", _payload("only_one", 1), subject="ref:other",
                           fetched_at="2026-01-01T00:00:00+08:00")
    df.add_player_snapshot(conn, "only_one", _payload("only_one", 2),
                           fetched_at="2026-01-02T00:00:00+08:00")
    assert df.backfill_snapshot_subject(conn, "ref:self") == 0


@needs_dataset
def test_owner_still_readable_after_second_owner(tmp_path) -> None:
    """插入第二人后本人仍能读自己的 B50，且输出里不出现他人标识。"""
    from miruku.app import build_context

    db_path = tmp_path / "b50.db"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.close()
    settings = Settings(
        db_path=db_path,
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
        divingfish_subject_ref="ref:self",
    )
    ctx = build_context(settings)
    try:
        df.add_player_snapshot(ctx.conn, "me", _payload("me", 14682))
        df.backfill_snapshot_subject(ctx.conn, "ref:self")
        b = ctx.tools["b50_summary"].handler()
        assert b["available"] is True and b["snapshot_rating"] == 14682

        df.add_player_snapshot(ctx.conn, "USER_B_TEST", _payload("USER_B_TEST", 99999),
                               subject="ref:other", fetched_at="2030-01-01T00:00:00+08:00")
        b2 = ctx.tools["b50_summary"].handler()
        assert b2["available"] is True and b2["snapshot_rating"] == 14682
        assert "USER_B_TEST" not in json.dumps(b2, ensure_ascii=False)
    finally:
        ctx.close()


# --------------------------------------------------------------- 鉴权 / 口令来源

def test_loopback_detection() -> None:
    """回环判定覆盖 127.0.0.1 / ::1 / localhost / testclient；公网地址与空值不算。"""
    from miruku.api.main import _is_loopback

    for h in ("127.0.0.1", "::1", "localhost", "testclient", "::ffff:127.0.0.1"):
        assert _is_loopback(h), h
    for h in ("8.8.8.8", "192.168.1.5", None, ""):
        assert not _is_loopback(h), h


def test_remote_request_without_token_is_403() -> None:
    """没配口令时非回环来源一律 403：宁可拒绝，也不默认放行。"""
    from fastapi import HTTPException

    from miruku.api import main as api

    req = SimpleNamespace(headers={}, client=SimpleNamespace(host="203.0.113.9"))
    with pytest.raises(HTTPException) as ei:
        api._require_token(req)
    assert ei.value.status_code == 403


def test_remote_request_with_token_ok() -> None:
    """带正确口令的远程请求放行。"""
    from miruku.api import main as api

    req = SimpleNamespace(headers={"x-api-token": "s3cret"}, client=SimpleNamespace(host="203.0.113.9"))
    orig = api.get_settings
    api.get_settings = lambda: Settings(api_token="s3cret")
    try:
        api._require_token(req)      # 只验口令被接受：正常返回即通过，异常会直接冒到用例外
    finally:
        api.get_settings = orig


def test_token_from_settings_not_only_env(monkeypatch) -> None:
    """口令从 Settings 读：写进 `.env` 也能生效。"""
    from miruku.api import main as api

    monkeypatch.delenv("MIRUKU_API_TOKEN", raising=False)
    orig = api.get_settings
    api.get_settings = lambda: Settings(api_token="from-env-file")
    try:
        assert api._configured_token() == "from-env-file"
        req = SimpleNamespace(headers={"x-api-token": "from-env-file"}, client=SimpleNamespace(host="127.0.0.1"))
        api._require_token(req)
    finally:
        api.get_settings = orig


def test_env_token_still_works(monkeypatch) -> None:
    """环境变量里的口令仍生效。"""
    from miruku.api import main as api

    monkeypatch.setenv("MIRUKU_API_TOKEN", "env-token")
    assert api._configured_token() == "env-token"


# --------------------------------------------------------------- 日志脱敏

def test_api_log_does_not_record_upstream_error_text(caplog) -> None:
    """日志只记异常类型，不记原文：原文含 key 末 4 位与 request_id。

    用桩上下文，不依赖 data/raw 与 data/miruku.db，保证干净检出也能跑。
    """
    from fastapi.testclient import TestClient

    from miruku.api import main as api
    from miruku.service import ChatService

    class _Boom:
        name = "boom"

        def complete(self, messages, tools):
            raise RuntimeError("AuthenticationError: Error code 401 api key ****1234 request_id=abc")

    # tool_ctx 必须是真 ToolContext：service._request_ctx 会对它做 dataclasses.replace
    from miruku.agent.tools import ToolContext

    stub_ctx = SimpleNamespace(
        tools={},
        system_prompt="stub",
        tool_ctx=ToolContext(conn=sqlite3.connect(":memory:")),
        settings=Settings(),
    )
    svc = ChatService(ctx=stub_ctx, backend_factory=lambda s: _Boom())
    # 同时注入 _ctx：/chat 在 try 之前会调 get_ctx()，干净检出里没有 data/ 会直接炸
    api.set_ctx(stub_ctx)
    api._service = svc
    try:
        client = TestClient(api.app)
        with caplog.at_level(logging.ERROR, logger="miruku.api"):
            r = client.post("/chat", json={"message": "x", "session_id": "p1-5"})
        assert r.status_code == 503
        text = caplog.text
        assert "RuntimeError" in text
        assert "AuthenticationError" not in text
        assert "****1234" not in text and "request_id" not in text
    finally:
        api.set_ctx(None)


# --------------------------------------------------------------- 别名展示上限

@needs_dataset
def test_alias_display_capped_at_three(tmp_path) -> None:
    """别名出口最多 3 条，总数单独给出，不要把整串倒给模型。"""
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path / "alias.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    ctx = build_context(settings)
    try:
        out = ctx.tools["song_detail"].handler(title="系ぎて")
        assert len(out["aliases"]) <= 3
        assert out["songs"][0]["alias_count"] >= len(out["aliases"])
    finally:
        ctx.close()
