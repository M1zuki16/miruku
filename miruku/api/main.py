"""HTTP 接口层（FastAPI + SSE）。

端点：
- `GET  /health`        存活、数据规模、模型状态、最近一次失败类别
- `GET  /status`        绑定状态（只回脱敏 QQ 与 token 指纹）
- `POST /bind`          绑定（只存 token 指纹）
- `POST /chat`          非流式问答
- `POST /chat/stream`   SSE 流式：tool_start / tool_end / message / done / error
- `GET  /version`       应用版本与数据版本
- `POST /session/reset` 丢掉某个会话的服务端上下文

保证：失败统一回 `{detail, code, hint, retryable, upstream_status}`，`code` 供前端挑文案；
日志只记类别与上游状态码，不记异常原文（原文含 key 末几位与 request_id）。
不负责：不做领域计算（`miruku/domain/`）、不持有会话状态（`miruku/service.py`）。

鉴权：配了 `MIRUKU_API_TOKEN` 就校验 `X-API-Token`；没配则只放行本机回环；
两条都不满足一律拒绝——把这个服务挂到公网而不配口令，等于把「本人成绩」交给任何调用者。

启动：`uv run uvicorn miruku.api.main:app --reload`
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import re
import sys
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import __version__
from ..agent.loop import LLMError, OpenAIBackend, ScriptedBackend, run_turn, run_turn_stream
from ..app import AppContext, build_context
from ..config import Settings, get_settings
from ..service import ChatService
from ..store import bindings, repo
from ..store import divingfish as df_store
from ..store.divingfish import mask_qq

logger = logging.getLogger("miruku.api")


def _setup_file_log() -> None:
    """把 API 异常同时写 `data/logs/api.log`：后台启动的服务出问题时，控制台已经没人看了。

    pytest 进程里不挂真实文件 handler。原因是实测污染：一次全量单测往这个文件追加 586 条
    ERROR，其中约 570 条是夹具抛出的 `RuntimeError: AuthenticationError: ...`，真实故障被淹没。
    """
    if os.environ.get("MIRUKU_API_LOG", "").strip() in {"0", "off", "none"} or "pytest" in sys.modules:
        return
    log_dir = Path(__file__).resolve().parents[2] / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    if any(isinstance(h, logging.FileHandler) for h in logger.handlers):
        return
    handler = logging.FileHandler(log_dir / "api.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


_setup_file_log()

APP_VERSION = __version__


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """启动即校验配置：坏配置当场失败，而不是「服务起来了、每个请求都 500」。

    以前 `get_ctx()` 是懒加载，`MIRUKU_LLM_TIMEOUT=abc` 这类错误要等到第一次请求才炸，
    而且回给页面的是光秃秃的 `Internal Server Error`——`start.ps1` 还会照常打开浏览器。
    """
    try:
        get_settings()
    except RuntimeError as exc:
        raise RuntimeError(f"{exc}（服务未启动）") from None
    yield


app = FastAPI(title="咪璐库", version=APP_VERSION, lifespan=_lifespan)

STATIC_DIR = Path(__file__).resolve().parent / "static"

#: 进程启动时间：界面据此显示「开的是哪个进程、开了多久」
STARTED_AT = datetime.now(UTC).isoformat(timespec="seconds")

#: 最近一次模型调用失败的分类（只存 kind / status / 时间，不含异常原文）
_last_llm_error: dict[str, Any] | None = None

#: 失败类别 → 给用户的一句话（前端按 `code` 选标题，`detail` 直接展示）。
#: `code` 是契约：`index.html` 的 `ERR_HEADLINE` 用同一套取值，加类别要两头一起加。
_LLM_HINTS: dict[str, str] = {
    "no_key": "未配置 MIRUKU_LLM_API_KEY：把 key 填进 .env 后重启服务",
    "auth": "模型鉴权失败：检查 MIRUKU_LLM_API_KEY 是否有效或已过期",
    "rate_limit": "模型被限流：稍后重试，或降低调用频率",
    "timeout": "模型响应超时：稍后重试；频繁超时可调大 MIRUKU_LLM_TIMEOUT",
    "network": "连不上模型服务：检查网络，或确认 MIRUKU_LLM_BASE_URL 正确",
    "server": "模型服务端错误：稍后重试",
    "bad_request": "请求被模型端拒绝：检查模型名与参数（MIRUKU_LLM_MODEL）",
    "http": "模型返回了非常规状态码：查看服务日志",
    "unknown": "服务暂时不可用，请稍后重试",
}

#: 工具失败 → 面向用户的固定文案。`reason` 只从这张表里取，绝不把原始 error 拼回给浏览器：
#: 原始异常可能带 API key、带查询参数的 URL、内部路径或堆栈。原始原因只留在服务端
#: `ToolCallRecord.error`（以及调用方自己的日志）里。
_TOOL_FAILURE_MESSAGES: dict[str, str] = {
    "confirm_required": "需要你先确认后才会继续这项操作。",
    "unknown_tool": "当前没有这个工具，请换一种方式查询。",
    "bilibili_unavailable": "B站检索暂时不可用，可以改用搜索链接，或稍后再试。",
    "intel_empty": "官方与第三方情报源都没有取到内容，可以查看官方渠道或稍后再试。",
    "timeout": "工具响应超时，请稍后重试。",
    "rate_limit": "工具请求被限流，请稍后再试。",
    "auth": "工具鉴权失败或没有权限，请检查相关凭据和权限设置后再试。",
    "network": "连接工具服务失败，请检查网络后再试。",
    "unavailable": "工具服务暂时不可用，请稍后再试。",
    "config": "工具缺少必要的配置、数据或依赖，请先完成相关设置或同步后再试。",
    "generic": "工具没有完成这项查询，请稍后再试或换一种方式查询。",
    "write_uncertain": "这次成绩操作没有确认完成，请先核对成绩记录，不要直接重复提交。",
}

#: 异常类型（冒号前的类名）优先于正文关键词：例如超时异常里附带 URL 的 `api_key=...`，
#: 仍应归类为超时，不能误判成鉴权失败。值均为 casefold 后片段。
_TOOL_FAILURE_EXCEPTION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("timeout", ("timeout", "timedout", "deadlineexceeded")),
    ("rate_limit", ("ratelimit", "toomanyrequests", "throttl")),
    ("auth", (
        "authentication", "permission", "unauthorized", "forbidden", "authorization",
        "invalidclient", "invalidtoken", "accessdenied", "credential",
    )),
    ("config", ("modulenotfound", "importerror", "filenotfound", "notconfigured", "notinstalled", "configerror")),
    ("network", ("connect", "network", "proxy", "sslerror", "dns")),
    ("unavailable", ("serviceunavailable", "internalserver", "badgateway", "servererror", "overloaded")),
)

#: 正文关键词（已去掉 URL，顺序即优先级）。只用来选固定文案与重试建议，不用于日志。
_TOOL_FAILURE_TEXT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("confirm_required", ("confirm_required", "等明确确认")),
    ("unknown_tool", ("未知工具", "unknown tool")),
    ("bilibili_unavailable", ("b站检索暂时不可用",)),
    ("intel_empty", ("情报源都没有取到内容",)),
    ("auth", (
        "鉴权", "未授权", "没有权限", "无权限", "权限不足", "禁止访问", "认证失败", "授权失败",
        "unauthorized", "forbidden", "authentication", "permission denied", "access denied",
        "invalid api key", "incorrect api key", "api key not valid", "api key expired",
        "missing api key", "no api key", "invalid_api_key", "invalid token", "invalid_token",
        "token expired", "token invalid", "credential",
    )),
    ("config", (
        "缺少", "未启用", "未配置", "未安装", "未加载", "未设置", "尚未配置", "尚未启用",
        "尚未同步", "未同步", "还没有", "先运行", "先跑", "暂时没有可用的定数数据",
        "not configured", "not installed", "not enabled", "disabled", "missing", "miruku_",
        "no module named", "command not found", "no such file or directory",
    )),
    ("timeout", ("超时", "timeout", "timed out", "timedout", "deadline exceeded", "响应时间过长")),
    ("rate_limit", (
        "限流", "请求过于频繁", "请求太频繁", "频率限制", "访问频繁",
        "too many requests", "rate limit", "rate_limit", "ratelimit", "throttl",
    )),
    ("network", (
        "连接失败", "连不上", "无法连接", "网络不可用", "网络错误", "网络异常", "网络连接",
        "connection refused", "connection reset", "connection aborted", "connection failed",
        "connection error", "connectionerror", "connecterror", "failed to connect", "could not connect",
        "name or service not known", "temporary failure in name resolution", "getaddrinfo",
        "network is unreachable", "nodename nor servname", "econnreset", "econnrefused", "enotfound",
        "eai_again", "proxyerror", "server disconnected", "disconnected", "certificate verify failed",
        "ssl handshake", "ssl:",
    )),
    ("unavailable", (
        "暂时不可用", "服务不可用", "temporarily unavailable", "service unavailable", "try again later",
        "bad gateway", "internal server error", "server error", "upstream error", "overloaded", "维护中",
    )),
)

_HTTP_STATUS_IN_ERROR = re.compile(r"(?<!\d)(401|403|408|429|500|502|503|504)(?!\d)")
_URL_IN_ERROR = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
_HTTP_STATUS_CATEGORIES: dict[str, str] = {
    "401": "auth", "403": "auth", "408": "timeout", "429": "rate_limit",
    "500": "unavailable", "502": "unavailable", "503": "unavailable", "504": "timeout",
}
_RETRYABLE_TOOL_FAILURES = frozenset({
    "bilibili_unavailable", "intel_empty", "timeout", "rate_limit", "network", "unavailable", "generic",
})
#: 成绩写入不幂等：超时/限流/generic 都可能是「已写入但回执丢了」，不能建议直接重试。
_NON_IDEMPOTENT_TOOLS = frozenset({"update_score"})


def _classify_tool_failure(error: str | None, tool_name: str = "") -> tuple[str, bool]:
    """服务端分类工具失败，返回 `(固定中文 reason, retryable)`；原始 `error` 不离开进程。

    retryable 是「重试可能有帮助」的建议，不是保证：超时/限流/网络/暂时不可用为 True；
    鉴权、配置、未知工具和需要确认的操作为 False。无类可归的只读查询失败归 generic=True；
    但 update_score 等非幂等操作遇到不确定失败时保守给 False，并提示先核对再决定。
    """
    raw = (error or "").casefold()
    # URL 查询参数（api_key=...&timeout=10）不能参与分类，否则会把鉴权/网络错误误判成超时。
    text = _URL_IN_ERROR.sub(" ", raw).strip()
    category = "generic"
    if text:
        head = text.split(":", 1)[0].strip()
        for name, needles in _TOOL_FAILURE_EXCEPTION_RULES:
            if any(needle in head for needle in needles):
                category = name
                break
        else:
            for name, needles in _TOOL_FAILURE_TEXT_RULES:
                if any(needle in text for needle in needles):
                    category = name
                    break
            else:
                status = _HTTP_STATUS_IN_ERROR.search(text)
                if status:
                    category = _HTTP_STATUS_CATEGORIES[status.group(1)]
    if tool_name in _NON_IDEMPOTENT_TOOLS and category not in {"confirm_required", "unknown_tool", "config", "auth"}:
        return _TOOL_FAILURE_MESSAGES["write_uncertain"], False
    return _TOOL_FAILURE_MESSAGES[category], category in _RETRYABLE_TOOL_FAILURES


def _tool_failure_fields(tool_name: str, error: str | None) -> dict[str, Any]:
    """`tool_end` 失败分支新增给浏览器的字段；只含固定文案与布尔值。"""
    reason, retryable = _classify_tool_failure(error, tool_name)
    return {"reason": reason, "retryable": retryable}


def _error_payload(exc: BaseException) -> dict[str, Any]:
    """把异常映射成可分流的响应体：`code` 给前端判分支，`hint` 给人看。

    只暴露类别与上游状态码。异常原文里有 key 末几位、request_id、provider 报错，
    这些进日志都嫌多，更不能回给前端。
    """
    if isinstance(exc, LLMError):
        kind, status, retryable = exc.kind, exc.status, exc.retryable
    else:
        kind, status, retryable = "unknown", None, True
    hint = _LLM_HINTS.get(kind, _LLM_HINTS["unknown"])
    return {
        "detail": hint,
        "code": kind,
        "hint": hint,
        "retryable": retryable,
        "upstream_status": status,
    }


def _record_llm_error(kind: str, status: int | None) -> None:
    global _last_llm_error
    _last_llm_error = {"kind": kind, "status": status, "at": datetime.now(UTC).isoformat(timespec="seconds")}


def _clear_llm_error() -> None:
    global _last_llm_error
    _last_llm_error = None

_ctx: AppContext | None = None
_service: ChatService | None = None


def get_service() -> ChatService:
    """取进程内唯一的会话服务（Web 多轮靠它跨请求保留上下文）。"""
    global _service
    if _service is None:
        _service = ChatService(ctx=get_ctx())
    return _service


@app.exception_handler(RequestValidationError)
async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """把 Pydantic 的英文 422 统一成中文 400，前端不必把英文报错原样摆给用户。"""
    return JSONResponse(
        status_code=400,
        content={"detail": "输入不合法：请发送 1–4000 字的文本", "code": "invalid_input"},
    )


#: 需要口令的接口清单，只作对照说明：真正的拦截是各端点自己调 `_require_token`，
#: 没有任何地方遍历这个元组。`/health` 与 `/version` 不拦，它们只暴露规模与版本号。
_PROTECTED_PATHS = ("/bind", "/status", "/chat", "/chat/stream", "/session/reset")

#: 视为「本机」的来源标识（TestClient 报的是 testclient）
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient", "::ffff:127.0.0.1"}


def _is_loopback(host: str | None) -> bool:
    return (host or "").strip().lower() in _LOOPBACK_HOSTS


def _configured_token() -> str:
    """口令来源：优先 `Settings.api_token`（同时读环境变量与 `.env`），再退回裸环境变量。

    早先只读 `os.environ`，把 `MIRUKU_API_TOKEN` 写进 `.env` 会静默失效——服务看着有口令，
    其实没配上。
    """
    settings = get_settings()
    token = (settings.api_token or "").strip()
    if token:
        return token
    return (os.environ.get("MIRUKU_API_TOKEN") or "").strip()


def _require_token(request: Request) -> None:
    """鉴权与来源限制，两条路满足一条才算通过。

    - 配了口令：必须带对 `X-API-Token`（恒定时间比较，避免按字节提前返回泄露前缀）；
    - 没配口令：只允许本机回环访问；
    - 都不满足：拒绝。这个接口能读到本人成绩，默认放行比默认拒绝难补救。
    """
    token = _configured_token()
    supplied = (request.headers.get("x-api-token") or "").strip()
    if token:
        # compare_digest 而不是 ==：普通比较会在第一个不同字节返回，泄露前缀
        if not hmac.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
            raise HTTPException(status_code=401, detail="未授权：缺少或错误的访问口令")
        return
    client_host = getattr(getattr(request, "client", None), "host", None)
    if not _is_loopback(client_host):
        raise HTTPException(
            status_code=403,
            detail="禁止访问：未设置 MIRUKU_API_TOKEN 时只允许本机访问",
        )


def get_ctx() -> AppContext:
    global _ctx
    if _ctx is None:
        _ctx = build_context(get_settings())
    return _ctx


def set_ctx(ctx: AppContext | None) -> None:
    """测试注入：换掉全局上下文，并清掉旧服务（它绑着上一份上下文）。"""
    global _ctx, _service
    _ctx = ctx
    _service = None


def _backend(settings: Settings, mock: bool):
    """选后端：mock 走脚本后端；没配 key 直接回 503，不去空等上游超时。"""
    if mock or settings.mock:
        return ScriptedBackend([{"content": "（mock）已收到。", "tool_calls": []}] * 50)
    if not settings.has_llm:
        raise HTTPException(status_code=503, detail="未配置 MIRUKU_LLM_API_KEY")
    return OpenAIBackend(
        base_url=settings.llm_base_url, api_key=settings.llm_api_key, model=settings.llm_model,
        temperature=settings.llm_temperature, timeout=settings.llm_timeout,
    )


class ChatRequest(BaseModel):
    """一次提问的入参；`session_id` 由前端生成，`region` 空串表示用服务端默认（cn）。"""

    message: str = Field(min_length=1, max_length=4000)
    session_id: str = "default"
    mock: bool = False
    # 前端地区切换：推荐曲目按该服收录过滤；空 = 用服务端默认（cn）
    region: Literal["", "cn", "jp", "intl", "usa", "all"] = ""


class BindRequest(BaseModel):
    qq: str
    token: str = ""
    user_key: str = "default"


class SessionResetRequest(BaseModel):
    session_id: str = "default"


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    """内置调试前端（单文件，无构建）。"""
    # 单文件前端会被直接改写；禁止启发式缓存，刷新即拿到当前磁盘版本。
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Cache-Control": "no-store, max-age=0", "Pragma": "no-cache"},
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    # 没有图标就给一个 1x1 透明 PNG，避免浏览器控制台 404 噪音
    return FileResponse(STATIC_DIR / "favicon.png", media_type="image/png")


@app.get("/health")
def health() -> dict[str, Any]:
    ctx = get_ctx()
    settings = ctx.settings
    return {
        "ok": True,
        "model": settings.llm_model,
        # 只看「有没有填 key」，不代表 key 有效：有效性只有真实调用能暴露
        "llm_ready": settings.has_llm and not settings.mock,
        "llm_key_present": settings.has_llm,
        # 最近一次失败类别：界面据此把「模型」chip 标成鉴权失败 / 限流 / 超时
        "llm_last_error": _last_llm_error,
        "mock": settings.mock,
        "app_version": APP_VERSION,
        "started_at": STARTED_AT,
        # 会话寿命：超过数量上限或空闲过久会被淘汰，这里只报当前存活数
        "active_sessions": _service.session_count if _service is not None else 0,
        "songs": ctx.conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0],
        "sheets": ctx.conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0],
    }


@app.get("/version")
def version() -> dict[str, Any]:
    ctx = get_ctx()
    row = ctx.conn.execute("SELECT version, release_date FROM versions ORDER BY release_date DESC LIMIT 1").fetchone()
    return {
        "app_version": APP_VERSION,
        # 两个版本分开给：region_version 是国服标签，data_version 是数据（日服）版本
        "region_version": ctx.settings.region_label,
        "data_version": row["version"],
        "data_release_date": row["release_date"],
        "data_snapshot": ctx.settings.data_snapshot,
        # 国服版本维度：来自 CrazyKidCN 国服曲库，按歌曲标注
        "cn_versions": [{"version": v, "songs": c} for v, c in repo.cn_versions(ctx.conn)],
        "cn_songs": ctx.conn.execute("SELECT COUNT(*) FROM cn_songs").fetchone()[0],
    }


@app.get("/status")
def status(request: Request, user_key: str = "default") -> dict[str, Any]:
    _require_token(request)
    ctx = get_ctx()
    rec = bindings.get(ctx.conn, user_key)
    binding: dict[str, Any] | None = None
    if rec:
        # 只回脱敏 QQ 与 token 指纹：明文 QQ 没有展示价值，泄露是净损失
        binding = {
            "user_key": rec.user_key,
            "platform": rec.platform,
            "qq_masked": mask_qq(rec.qq),
            "token_fp": rec.token_fp,
            "created_at": rec.created_at,
            "last_sync_at": rec.last_sync_at,
            "last_rating": rec.last_rating,
            "note": rec.note,
        }
    return {
        "bound": bool(rec),
        "binding": binding,
        # 「绑定」与「成绩快照」是两件事：只跑过 df_sync 的人 bound=false，但「我的 B50」可用。
        # 两个字段分开给，前端与 CLI 才不用自己猜。
        "snapshot": df_store.snapshot_summary(ctx.conn, ctx.settings.divingfish_subject_ref),
        "model": ctx.settings.llm_model,
    }


@app.post("/bind")
def bind(req: BindRequest, request: Request) -> dict[str, Any]:
    _require_token(request)
    ctx = get_ctx()
    token = req.token or ctx.settings.divingfish_import_token
    try:
        rec = bindings.bind(ctx.conn, user_key=req.user_key, qq=req.qq, token=token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "qq_masked": mask_qq(rec.qq), "token_fp": rec.token_fp}


@app.post("/chat", response_model=None)
def chat(req: ChatRequest, request: Request) -> dict[str, Any] | JSONResponse:
    _require_token(request)
    ctx = get_ctx()
    if req.mock or ctx.settings.mock:
        backend = _backend(ctx.settings, True)
        messages = [{"role": "system", "content": ctx.system_prompt}, {"role": "user", "content": req.message}]
        result = run_turn(backend, ctx.tools, messages)
        return {"reply": result.final_text, "stop_reason": result.stop_reason, "tool_calls": []}
    service = get_service()
    try:
        result = service.ask(req.message, req.session_id, req.region or None)
    except LLMError as exc:
        # 只记类别与上游状态码：原文含 key 末 4 位与 request_id，进日志等于把它们抄一遍
        logger.error("chat failed: kind=%s status=%s", exc.kind, exc.status)
        _record_llm_error(exc.kind, exc.status)
        return JSONResponse(status_code=503, content=_error_payload(exc))
    except Exception as exc:  # noqa: BLE001
        logger.error("chat failed: kind=unknown exc=%s", type(exc).__name__)
        _record_llm_error("unknown", None)
        return JSONResponse(status_code=503, content=_error_payload(exc))
    _clear_llm_error()
    return {
        "reply": result.final_text,
        "stop_reason": result.stop_reason,
        "tool_calls": [
            {"name": r.name, "ok": r.ok, "ms": r.duration_ms, "arguments": r.arguments}
            for r in result.tool_calls
        ],
    }


@app.post("/session/reset")
def session_reset(req: SessionResetRequest, request: Request) -> dict[str, Any]:
    """丢掉某个会话的服务端上下文。

    前端「新对话」早先只换一个 UUID，服务端旧会话到 TTL 才释放；现在点一次就清一次，
    顺带把「已推荐曲目」账本一起清掉。
    """
    _require_token(request)
    get_service().reset(req.session_id)
    return {"ok": True, "session_id": req.session_id}


def _sse(event: str, payload: dict[str, Any]) -> str:
    """按 SSE 帧格式拼一条事件：`event:` 行 + `data:` 行 + 空行结尾。"""
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/chat/stream")
def chat_stream(req: ChatRequest, request: Request) -> StreamingResponse:
    """SSE 流式问答：逐事件转发，出错时补一条 `error` 事件。

    `tool_end` 契约：始终有 `name` / `ok` / `ms`；`ok=true` 不带失败字段；
    `ok=false` 追加 `reason`（固定中文原因，问题 + 可做的下一步）与 `retryable`（布尔建议）。
    原始 `ToolCallRecord.error` 只读不写进 SSE，避免异常/密钥/URL/路径/堆栈泄露。

    客户端中途断开（生成器被 close）时不再补事件。mock 路径没有会话可回滚；
    真实路径由 `ChatService.stream` 的 finally 回滚到轮前快照，否则会话里会留下孤立的
    assistant.tool_calls，下一轮必然失败。
    """
    _require_token(request)
    ctx = get_ctx()
    if req.mock or ctx.settings.mock:
        backend = _backend(ctx.settings, True)
        messages = [{"role": "system", "content": ctx.system_prompt}, {"role": "user", "content": req.message}]
        events = run_turn_stream(backend, ctx.tools, messages)
    else:
        service = get_service()
        events = service.stream(req.message, req.session_id, req.region or None)

    def gen() -> Iterator[str]:
        try:
            for kind, payload in events:
                if kind == "tool_start":
                    yield _sse("tool_start", {"name": payload})
                elif kind == "tool_end":
                    data: dict[str, Any] = {"name": payload.name, "ok": payload.ok, "ms": payload.duration_ms}
                    if not payload.ok:
                        data.update(_tool_failure_fields(payload.name, payload.error))
                    yield _sse("tool_end", data)
                elif kind == "message":
                    yield _sse("message", {"text": payload})
                elif kind == "done":
                    _clear_llm_error()
                    yield _sse("done", {"stop_reason": payload.stop_reason, "steps": payload.steps})
        except Exception as exc:  # noqa: BLE001
            # SSE 里的异常同样只回类别与状态码：provider 报错、密钥、request_id 都不到前端
            payload = _error_payload(exc)
            logger.error(
                "chat stream failed: kind=%s status=%s", payload["code"], payload["upstream_status"]
            )
            _record_llm_error(str(payload["code"]), payload["upstream_status"])
            yield _sse("error", {"error": payload["detail"], **payload})

    return StreamingResponse(gen(), media_type="text/event-stream")
