"""会话服务：把 `app` 装配与 `run_turn` 包成「一句话进、一句话出」。

CLI 单轮与接口层多轮都复用这里的装配与工具；多轮会话状态只在这一层维护
（`cli chat` 自己管消息列表，不经过本类）。
保证：会话按 `session_key` 隔离；每轮结束时只保留最近 8 个 user 轮（`_trim_rounds`）；
空闲 24h 或会话数超过 200 时回收；一轮失败或 SSE 中断时回滚到轮前快照。
不负责：不选工具、不算分、不拼 SQL。

链路见 `docs/architecture.md §4`；会话回收与裁剪的边界都在本文件里，没有第二处实现。
"""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .agent.loop import ChatBackend, TurnResult, run_turn, run_turn_stream
from .agent.tools import ToolContext, build_tools
from .app import AppContext, build_context
from .config import Settings, get_settings
from .domain.practice import RecommendationLedger

#: 会话数上限：超过就淘汰最久没用的那个（多标签、爬虫都会堆会话）
DEFAULT_MAX_SESSIONS = 200
#: 空闲多久算过期（秒）
DEFAULT_SESSION_TTL = 24 * 3600


@dataclass
class Session:
    """一个会话的全部状态：消息、已推荐曲目、最近使用时间。"""

    messages: list[dict[str, Any]] = field(default_factory=list)
    #: 本会话已推荐过的曲目（「再推荐几首」时跳过，见 `RecommendationLedger`）
    practice_ledger: RecommendationLedger = field(default_factory=RecommendationLedger)
    #: 最近一次被使用的时间（monotonic），TTL / LRU 淘汰用
    last_used: float = 0.0


def _repair_tool_pairs(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """去掉「assistant 声称调了工具、结果却没回来」的悬空对。

    客户端在工具调用中途断开时，会话里会留下孤立的 `assistant.tool_calls`；OpenAI 兼容端点
    下一次直接报 `tool_calls must be followed by tool messages`，表现是「下一轮永远 503，
    刷新页面才好」。这里是防御性修复，不是正常路径。

    丢 assistant 时必须连它**已经回来的** tool 结果一起丢：一个 assistant 带 2 个 tool_call、
    只回了 1 个 result 时，会剩一条孤儿 tool 消息，上游照样拒。
    """
    if not messages:
        return messages
    out: list[dict[str, Any]] = []
    pending: dict[str, int] = {}          # tool_call_id -> out 里 assistant 的下标
    assistant_calls: dict[int, set[str]] = {}  # assistant 下标 -> 它的全部 tool_call_id
    for msg in messages:
        role = msg.get("role")
        if role == "assistant" and msg.get("tool_calls"):
            calls = {str((call or {}).get("id") or "") for call in msg["tool_calls"]}
            calls.discard("")
            assistant_calls[len(out)] = calls
            for cid in calls:
                pending[cid] = len(out)
            out.append(msg)
        elif role == "tool":
            pending.pop(str(msg.get("tool_call_id") or ""), None)
            out.append(msg)
        else:
            out.append(msg)
    if not pending:
        return out
    # 有悬空的 tool_call → 丢掉这些 assistant 消息，连同它们**所有**已回来的 tool 结果
    drop_idx = set(pending.values())
    drop_calls: set[str] = set()
    for idx in drop_idx:
        drop_calls |= assistant_calls.get(idx, set())
    cleaned: list[dict[str, Any]] = []
    for i, msg in enumerate(out):
        if i in drop_idx:
            continue
        if msg.get("role") == "tool" and str(msg.get("tool_call_id") or "") in drop_calls:
            continue
        cleaned.append(msg)
    return cleaned


#: 会话保留的最近轮数：一个「轮」= 一条 user 消息，到下一个 user 之前的所有 assistant/tool
DEFAULT_KEEP_ROUNDS = 8


def _trim_rounds(
    messages: list[dict[str, Any]], limit_rounds: int = DEFAULT_KEEP_ROUNDS
) -> list[dict[str, Any]]:
    """按用户轮次裁剪：保留最近 `limit_rounds` 轮，从一条 user 消息起，工具对保持完整。

    为什么按轮不按条数：一个工具密集的回合能占 8 条消息（user + assistant.tool_calls +
    6×tool + assistant）。按条数裁时，8 轮 73 条裁到 19 条只剩 2 个 user 轮，
    用户感受到的是「它忘了我刚才说的分数」。一个回合用几次工具，用户不可控。
    """
    if not messages:
        return messages
    system = messages[0] if messages[0].get("role") == "system" else None
    body = messages[1:] if system else list(messages)
    user_positions = [i for i, msg in enumerate(body) if msg.get("role") == "user"]
    if len(user_positions) <= limit_rounds or limit_rounds <= 0:
        return messages
    cut = body[user_positions[-limit_rounds]:]
    # 防御：万一某个回合被从中间截断（理论上不会，user 边界一定是轮首）
    while cut and cut[0].get("role") != "user":
        cut = cut[1:]
    while cut and cut[0].get("role") == "tool":
        cut = cut[1:]
    return ([system] if system else []) + cut


#: 合法的 region 取值；非法值不报错，按服务端默认处理（前端下拉框能传空串）
REGIONS = {"cn", "jp", "intl", "usa", "all"}


class ChatService:
    """线程安全的轻量会话管理。单进程够用；多进程部署要换 Redis 或粘性会话。

    并发模型：
    - 每个 session 一把锁，只保护该会话 `messages` 的追加与裁剪；
    - 不同会话完全并行（早先是整轮持一把全局锁，4 路并发被串成 4 倍墙钟）；
    - 「按哪个服过滤」不写回共享 `ToolContext`，而是每次调用克隆一份（`_request_ctx`），
      所以 region 天然按请求隔离，不需要锁；
    - 工具字典按请求重建（16 个 `Tool` + `partial`，微秒级）；别名索引走 `_alias_index`
      共享，不重复构建。
    """

    def __init__(self, settings: Settings | None = None, ctx: AppContext | None = None,
                 backend_factory: Callable[[Settings], ChatBackend] | None = None,
                 max_sessions: int = DEFAULT_MAX_SESSIONS,
                 session_ttl: float = DEFAULT_SESSION_TTL) -> None:
        self.settings = settings or get_settings()
        self._ctx = ctx
        self._sessions: dict[str, Session] = {}
        self._session_locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()      # 只保护上面两个 dict 的结构
        self._backend_factory = backend_factory
        # 会话寿命：前端每点一次「新对话」就生成新 UUID，不淘汰会一直涨。
        # TTL 清空闲会话，数量上限兜住突发（多标签页、爬虫）。
        self.max_sessions = max(1, int(max_sessions))
        self.session_ttl = float(session_ttl)

    @property
    def ctx(self) -> AppContext:
        if self._ctx is None:
            self._ctx = build_context(self.settings)
        return self._ctx

    def _backend(self) -> ChatBackend:
        if self._backend_factory:
            return self._backend_factory(self.settings)
        from .agent.loop import LLMError, OpenAIBackend

        # 没配 key 就别敲上游：否则要么等满 MIRUKU_LLM_TIMEOUT（默认 60s）才报错，
        # 要么拿回一个 401，用户最终只看到「服务暂时不可用」，看不出是没配 key。
        if not self.settings.has_llm:
            raise LLMError("no_key")
        return OpenAIBackend(
            base_url=self.settings.llm_base_url, api_key=self.settings.llm_api_key,
            model=self.settings.llm_model, temperature=self.settings.llm_temperature,
            timeout=self.settings.llm_timeout,
        )

    def _session_lock(self, session_key: str) -> threading.Lock:
        """取（或创建）该会话专属锁；dict 结构本身由 `_locks_guard` 保护。"""
        with self._locks_guard:
            lock = self._session_locks.get(session_key)
            if lock is None:
                lock = self._session_locks[session_key] = threading.Lock()
            return lock

    def _session(self, session_key: str) -> Session:
        """取（或新建）会话；取之前先清过期、超上限时淘汰一个。只碰 `_locks_guard` 管的两个 dict。"""
        now = time.monotonic()
        with self._locks_guard:
            self._purge_expired(now)
            session = self._sessions.get(session_key)
            if session is None:
                if len(self._sessions) >= self.max_sessions:
                    self._evict_lru()
                session = self._sessions[session_key] = Session()
            session.last_used = now
            return session

    def _busy(self, session_key: str) -> bool:
        """该会话是否正在跑一轮（锁被持有）。

        淘汰与过期清理都要先问它：清掉正在跑的那一轮，结果会写回一个已经不在字典里的对象，
        用户看到的是上下文突然消失。
        """
        lock = self._session_locks.get(session_key)
        return lock is not None and lock.locked()

    def _purge_expired(self, now: float) -> None:
        """清掉空闲超过 TTL 的会话，跳过正在跑的那几个。"""
        if self.session_ttl <= 0:
            return
        expired = [
            key for key, sess in self._sessions.items()
            if now - sess.last_used > self.session_ttl and not self._busy(key)
        ]
        for key in expired:
            self._sessions.pop(key, None)
            self._session_locks.pop(key, None)

    def _evict_lru(self) -> None:
        """淘汰最久没用的会话，跳过正在跑的；全都忙就这一次不淘汰（宁可暂时超额）。"""
        candidates = [
            (sess.last_used, key) for key, sess in self._sessions.items() if not self._busy(key)
        ]
        if not candidates:
            return
        _, key = min(candidates)
        self._sessions.pop(key, None)
        self._session_locks.pop(key, None)

    @property
    def session_count(self) -> int:
        with self._locks_guard:
            return len(self._sessions)

    def _request_ctx(
        self, region: str | None, practice_ledger: RecommendationLedger | None = None
    ) -> tuple[ToolContext, dict[str, Any]]:
        """按请求克隆一份 ToolContext（共享连接与缓存），返回 `(tool_ctx, tools)`。

        region 因此是请求私有的：并发请求各用各的服，不需要全局锁。
        `practice_ledger` 是本会话的「已推荐曲目」账本，可变对象随克隆共享同一个实例，
        所以「再推荐几首」能接着上一批往下取，而不同会话互不影响。
        """
        base = self.ctx.tool_ctx
        srv = region if region and region in REGIONS else base.region_server
        req_ctx = dataclasses.replace(base, region_server=srv, practice_ledger=practice_ledger)
        return req_ctx, build_tools(req_ctx)

    def ask(self, text: str, session_key: str = "default", region: str | None = None) -> TurnResult:
        """跑一轮非流式问答，返回 `TurnResult`；失败时把会话回滚到轮前快照再抛出。

        接 `BaseException` 而不是 `Exception`：Ctrl-C 这类中断同样不该把半轮消息留在会话里。
        """
        lock = self._session_lock(session_key)
        with lock:
            session = self._session(session_key)
            if not session.messages:
                session.messages = [{"role": "system", "content": self.ctx.system_prompt}]
            snapshot = list(session.messages)      # 轮前快照，失败/中断时回滚
            ledger_snapshot = session.practice_ledger.snapshot()
            # 先修悬空工具对再追加本轮问题：否则旧洞会带进新一轮的请求里
            session.messages = _repair_tool_pairs(session.messages)
            session.messages.append({"role": "user", "content": text})
            try:
                _req_ctx, tools = self._request_ctx(region, session.practice_ledger)
                result = run_turn(self._backend(), tools, session.messages,
                                  max_steps=self.settings.llm_max_steps)
                # 只有跑完才裁剪写回；裁剪按轮，不按消息条数（见 `_trim_rounds`）
                session.messages = _trim_rounds(result.messages)
                return result
            except BaseException:
                session.messages = snapshot        # 不留半轮脏消息
                session.practice_ledger.restore(ledger_snapshot)  # 没答出来的推荐不算「已推」
                raise

    def stream(self, text: str, session_key: str = "default", region: str | None = None):
        """SSE 用：边跑边 yield，收齐 `done` 后按轮次裁剪并写回会话。

        只持该会话的锁，不同会话并行；region 由 `_request_ctx` 按请求隔离。

        边界：生成器被客户端 close（GeneratorExit）或中途抛错时回滚到轮前快照。
        不回滚的话会留下孤立的 `assistant.tool_calls`，下一轮必然 503（见 `_repair_tool_pairs`）。
        `completed` 只在真的收到 `done` 时置真：没收到就不算答完，账本也一起回滚。
        """
        lock = self._session_lock(session_key)
        lock.acquire()
        session = self._session(session_key)
        if not session.messages:
            session.messages = [{"role": "system", "content": self.ctx.system_prompt}]
        session.messages = _repair_tool_pairs(session.messages)
        snapshot = list(session.messages)
        ledger_snapshot = session.practice_ledger.snapshot()
        session.messages.append({"role": "user", "content": text})
        messages = session.messages
        final_messages = messages
        completed = False
        try:
            _req_ctx, tools = self._request_ctx(region, session.practice_ledger)
            for event in run_turn_stream(self._backend(), tools, messages,
                                         max_steps=self.settings.llm_max_steps):
                if event[0] == "done":
                    final_messages = event[1].messages
                    completed = True
                yield event
            if completed:
                session.messages = _trim_rounds(final_messages)
        finally:
            if not completed:
                session.messages = snapshot
                session.practice_ledger.restore(ledger_snapshot)  # 没答出来的推荐不算「已推」
            lock.release()

    def reset(self, session_key: str = "default") -> None:
        """丢掉一个会话（消息与账本一起丢）；前端「新对话」与 `/session/reset` 都走这里。"""
        with self._locks_guard:
            self._sessions.pop(session_key, None)
            self._session_locks.pop(session_key, None)

    def close(self) -> None:
        """关闭底层数据库连接并清掉装配结果；测试与进程退出时用。"""
        if self._ctx is not None:
            self._ctx.close()
            self._ctx = None


_SERVICE: ChatService | None = None


def get_service() -> ChatService:
    """进程内单例。接口层用它跨请求保留会话；CLI 不用，单轮问答不需要会话。"""
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = ChatService()
    return _SERVICE
