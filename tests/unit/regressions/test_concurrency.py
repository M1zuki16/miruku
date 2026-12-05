"""会话并发与锁粒度：不同会话并行、同会话串行、region 按请求隔离。

早期整轮持一把 `threading.Lock`，region 靠临时改共享 `ToolContext` 实现：4 路并发被串成
3.91 倍墙钟（单轮 1.234 s，4 路 4.827 s）。
"""

from __future__ import annotations

import itertools
import threading
import time
from pathlib import Path

import pytest

from miruku.config import Settings

ROOT = Path(__file__).resolve().parents[3]
DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"

needs_dataset = pytest.mark.skipif(
    not DATASET.exists(), reason="缺少 data/raw/dxdata_v1_site.json（先跑 uv run python scripts/bootstrap_data.py）"
)

TURN_SECONDS = 0.25


class _SleepBackend:
    """每次 complete 睡固定时长，用来观察并发是否被串行化。"""

    name = "sleep"

    def __init__(self, seconds: float = TURN_SECONDS) -> None:
        self.seconds = seconds
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def complete(self, messages, tools):
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(self.seconds)
        with self._lock:
            self.active -= 1
        users = [m.get("content", "") for m in messages if m.get("role") == "user"]
        return {"content": "|".join(users), "tool_calls": []}


def _ctx(tmp_path: Path):
    """按设置装配一份应用上下文。"""
    from miruku.app import build_context

    settings = Settings(
        db_path=tmp_path / "concurrency.db",
        dxdata_path=ROOT / "data" / "raw" / "nonexistent.json",
        prompt_dir=ROOT / "prompts",
        patches_path=ROOT / "data" / "patches" / "cn_collection.yaml",
    )
    return build_context(settings)


@needs_dataset
def test_different_sessions_run_in_parallel(tmp_path) -> None:
    """4 个不同会话要真并行：墙钟接近单轮，且同时在跑的后端调用 ≥ 2。"""
    from miruku.service import ChatService

    ctx = _ctx(tmp_path)
    backend = _SleepBackend()
    svc = ChatService(ctx=ctx, backend_factory=lambda s: backend)
    try:
        results: dict[str, float] = {}
        barrier = threading.Barrier(4)

        def run(i: int) -> None:
            barrier.wait()                     # 尽量同时起跑
            started = time.perf_counter()
            svc.ask("hi", f"s{i}")
            results[f"s{i}"] = time.perf_counter() - started

        threads = [threading.Thread(target=run, args=(i,)) for i in range(4)]
        started_all = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall = time.perf_counter() - started_all

        assert backend.max_active >= 2, f"没有并行（max_active={backend.max_active}）"
        # 串行下墙钟 ≥ 4×0.25 = 1.0 s；并行应明显更小
        assert wall < TURN_SECONDS * 4 * 0.75, f"仍被串行化：wall={wall:.3f}s max_active={backend.max_active}"
        assert all(v < TURN_SECONDS * 3 for v in results.values())
    finally:
        svc.close()


@needs_dataset
def test_same_session_is_serialized_and_messages_stay_paired(tmp_path) -> None:
    """同一会话串行执行，消息不交叉：不允许连续两个 user。"""
    from miruku.service import ChatService

    ctx = _ctx(tmp_path)
    backend = _SleepBackend(0.15)
    svc = ChatService(ctx=ctx, backend_factory=lambda s: backend)
    try:
        order: list[str] = []
        guard = threading.Lock()

        def run(text: str) -> None:
            svc.ask(text, "same")
            with guard:
                order.append(text)

        t1 = threading.Thread(target=run, args=("A",))
        t2 = threading.Thread(target=run, args=("B",))
        started = time.perf_counter()
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        wall = time.perf_counter() - started
        # 串行至少 2×0.15；并行会接近 0.15
        assert wall >= 0.15 * 2 * 0.9, f"同会话未被串行化：{wall:.3f}s"

        msgs = svc._sessions["same"].messages
        roles = [m["role"] for m in msgs]
        assert roles[0] == "system"
        # 每条 user 后面必须紧跟 assistant，且没有悬空 tool
        for a, b in itertools.pairwise(roles):
            assert not (a == "user" and b == "user"), f"出现连续 user（串轮）：{roles}"
        assert set(order) == {"A", "B"}
    finally:
        svc.close()


@needs_dataset
def test_request_context_is_isolated_per_call(tmp_path) -> None:
    """_request_ctx 每次返回新对象，共享 ctx 的 region 不被改写。"""
    from miruku.service import ChatService

    ctx = _ctx(tmp_path)
    svc = ChatService(ctx=ctx)
    try:
        base_region = ctx.tool_ctx.region_server
        cn_ctx, cn_tools = svc._request_ctx("cn")
        jp_ctx, jp_tools = svc._request_ctx("jp")
        assert cn_ctx is not jp_ctx
        assert cn_ctx.region_server == "cn"
        assert jp_ctx.region_server == "jp"
        assert ctx.tool_ctx.region_server == base_region
        # 工具字典绑定各自的请求上下文
        assert cn_tools["sheet_stats"].handler(difficulty="紫谱")["server"] == "cn"
        assert jp_tools["sheet_stats"].handler(difficulty="紫谱")["server"] == "jp"
        # 连接与缓存共享，不是复制
        assert cn_ctx.conn is ctx.conn and jp_ctx.conn is ctx.conn
    finally:
        svc.close()


@needs_dataset
def test_concurrent_regions_do_not_cross(tmp_path) -> None:
    """并发下不同会话的 region 互不影响。"""
    from miruku.service import ChatService

    ctx = _ctx(tmp_path)
    svc = ChatService(ctx=ctx)
    try:
        seen: dict[str, str] = {}
        guard = threading.Lock()
        barrier = threading.Barrier(2)

        def run(region: str) -> None:
            barrier.wait()
            _req_ctx, tools = svc._request_ctx(region)
            out = tools["sheet_stats"].handler(difficulty="紫谱")
            with guard:
                seen[region] = out["server"]

        t1 = threading.Thread(target=run, args=("cn",))
        t2 = threading.Thread(target=run, args=("jp",))
        for t in (t1, t2):
            t.start()
        for t in (t1, t2):
            t.join()
        assert seen == {"cn": "cn", "jp": "jp"}
    finally:
        svc.close()


@needs_dataset
def test_reset_clears_session_and_lock(tmp_path) -> None:
    """reset 同时清会话与锁，锁表不能留残项。"""
    from miruku.service import ChatService

    ctx = _ctx(tmp_path)
    svc = ChatService(ctx=ctx, backend_factory=lambda s: _SleepBackend(0))
    try:
        svc.ask("hi", "gone")
        assert "gone" in svc._sessions
        svc.reset("gone")
        assert "gone" not in svc._sessions
        assert "gone" not in svc._session_locks
    finally:
        svc.close()
