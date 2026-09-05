"""断网自检：`MIRUKU_MOCK=1` 下工具与 `/chat` 必须可用，且不允许任何外网连接。

实现：进程内把 `socket.connect` 与 `create_connection` 换成抛异常，任一外网尝试都会失败。
前置：依赖已装（`uv sync`）；不需要模型 key。
产物：只打印 `{ok, mock, checks, failures}`，不写盘。
幂等：只读本地 SQLite 与 mock 夹具。
失败：任一检查失败退出码 1，并列出失败项。
用法：`uv run python scripts/offline_smoke.py`

"""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 必须在 import miruku 前设置，确保 Settings 读到 mock
os.environ["MIRUKU_MOCK"] = "1"
os.environ.setdefault("HTTP_PROXY", "http://127.0.0.1:9")
os.environ.setdefault("HTTPS_PROXY", "http://127.0.0.1:9")

_orig_connect = socket.socket.connect
_orig_getaddrinfo = socket.getaddrinfo


_LOOPBACK = {"127.0.0.1", "::1", "localhost", "0.0.0.0", ""}


def _blocked_connect(self, addr, *args, **kwargs):
    host = addr[0] if isinstance(addr, (tuple, list)) and addr else ""
    if host in _LOOPBACK:
        return _orig_connect(self, addr)
    raise OSError("offline-smoke: outbound network disabled")


def _blocked_getaddrinfo(host, *args, **kwargs):
    if host not in _LOOPBACK:
        raise OSError(f"offline-smoke: DNS disabled ({host})")
    return _orig_getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _blocked_connect  # type: ignore[assignment]
socket.getaddrinfo = _blocked_getaddrinfo  # type: ignore[assignment]

failures: list[str] = []


def check(name: str, fn) -> None:
    try:
        result = fn()
        if result is False or result is None:
            failures.append(f"{name}: returned {result!r}")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {type(exc).__name__}: {exc}")


def main() -> int:
    from miruku.app import build_context

    ctx = build_context()
    tools = ctx.tools
    try:
        check("search_songs", lambda: tools["search_songs"].handler(keyword="系ぎて")["found"] is True)
        check("song_detail", lambda: tools["song_detail"].handler(title="系ぎて")["found"] is True)
        check("level_lookup", lambda: tools["level_lookup"].handler(internal_level=14.7)["count"] > 0)
        check("sheet_stats", lambda: tools["sheet_stats"].handler(difficulty="紫谱")["count"] > 0)
        check("calc_single_rating", lambda: tools["calc_single_rating"].handler(
            internal_level=13.7, achievement_percent=100.5)["rating"] > 0)
        check("practice_catalog", lambda: "分档" in tools["practice_catalog"].handler(current_rating=7000)["plan_text"])
        check("b50_summary", lambda: "available" in tools["b50_summary"].handler())
        check("video_query", lambda: bool(tools["video_query"].handler(song="系ぎて")))
        check("bilibili_search", lambda: len(tools["bilibili_search"].handler(keyword="系ぎて")["items"]) > 0)
        check("web_search", lambda: len(tools["web_search"].handler(query="舞萌 2026")["results"]) > 0)

        from fastapi.testclient import TestClient

        from miruku.api.main import app

        client = TestClient(app)
        r = client.post("/chat", json={"message": "你好", "mock": True})
        if r.status_code != 200 or "mock" not in r.text:
            failures.append(f"/chat mock: status={r.status_code} body={r.text[:120]}")
    finally:
        ctx.close()

    out = {"ok": not failures, "mock": True, "checks": 10, "failures": failures}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    # 恢复（便于同进程后续使用；进程退出前无影响）
    socket.socket.connect = _orig_connect  # type: ignore[assignment]
    socket.getaddrinfo = _orig_getaddrinfo  # type: ignore[assignment]
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
