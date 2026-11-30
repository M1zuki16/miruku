"""水鱼 OAuth 流程：发现文档、PKCE、设备码、换票、查分器端点（包内实现）。

保证：端点地址运行时从 `.well-known` 读，只硬编码根地址；错误一律映射成 `token.py` 里
那几种可判定的异常，调用方按类型分支即可。
不负责：令牌缓存与刷新（`token.py` 的 `_TokenMixin`）、业务判断（工具层）。

边界：HTTP 4xx/5xx 也算「有响应」，交给上层映射；只有连不上或超时才抛 `DFNetworkError`。
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import Any

from .token import (
    DFAgreementError,
    DFAPIError,
    DFAuthError,
    DFNetworkError,
    DFRateLimited,
    DFScopeError,
    DFTokenExpired,
    Token,
    _message_of,
    _TokenMixin,
)

AUTH_ROOT = "https://auth.diving-fish.com"
PROBER_BASE = {
    "maimaidxprober": "https://www.diving-fish.com/api/maimaidxprober",
    "chunithmprober": "https://www.diving-fish.com/api/chunithmprober",
}
UA = "miruku/1.0 (+personal assistant)"

# 「最高权限」= 7 项全开；实际生效 = 本值 ∩ 应用已批准 ∩ 用户已授权。
# 请求多余 scope 会被拒（invalid_scope），所以默认值只在这里维护一份。
ALL_SCOPES = (
    "openid",
    "profile",
    "prober.profile.read",
    "prober.records.read",
    "prober.records.write",
    "chunithm.records.read",
    "chunithm.records.write",
)
READ_SCOPES = ("openid", "profile", "prober.profile.read", "prober.records.read")
DISCOVERY_TTL = 300.0

Transport = Callable[[str, str, Mapping[str, str], bytes | None], tuple[int, Mapping[str, str], bytes]]


# --------------------------------------------------------------------------- 工具函数


def mask(token: str) -> str:
    """脱敏：`eyJ0eX...M2Nh`；空串保持空，长度 ≤ 12 时给 `***`（短串露头露尾等于全露）。"""
    if not token:
        return ""
    return token[:6] + "..." + token[-4:] if len(token) > 12 else "***"


def pkce_pair() -> tuple[str, str]:
    """生成 `(verifier, challenge)`；只支持 S256，`plain` 不实现。"""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def subject_ref(client_id: str, external_id: str) -> str:
    """`subject=ref:` 的摘要：`sha256(f"{client_id}:{external_id}")`，小写 64 位十六进制。

    混入 `client_id` 是要求：同一用户在不同应用里得到不同标识。换算法就等于换了个人，
    而且失败时返回的同样是 `consent_required`，看不出是算法变了，所以拼接规则写进文档。
    """
    return hashlib.sha256(f"{client_id}:{external_id}".encode()).hexdigest()


def _urllib_transport(
    url: str, method: str, headers: Mapping[str, str], body: bytes | None, timeout: float = 20.0
) -> tuple[int, Mapping[str, str], bytes]:
    """urllib 默认传输：把 4xx/5xx 也当响应返回，只有连不上才抛 `DFNetworkError`。"""
    req = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:  # 4xx/5xx 也是响应，交给上层映射
        return exc.code, dict(exc.headers or {}), exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise DFNetworkError(f"请求失败：{reason}") from exc


# --------------------------------------------------------------------------- 客户端


class OAuthClient(_TokenMixin):
    """水鱼账号 OAuth 客户端。文档、设备码、换票、查分器端点都在这一个对象上。

    用法：

    ```python
    c = OAuthClient("62dd...", client_secret=os.getenv("MIRUKU_DIVINGFISH_CLIENT_SECRET", ""))
    c.client_mode                  # 'confidential' | 'public'
    dev = c.device_authorization() # 把 verification_uri_complete 给用户
    tok = c.bind("qq:123456")      # 轮询到绑定成功；confidential 这步可省
    c.get("/player/records", tok=tok)
    ```
    """

    def __init__(
        self,
        client_id: str,
        client_secret: str = "",
        *,
        mode: str = "auto",
        scope: str | tuple[str, ...] = ALL_SCOPES,
        token_store: str | Path | None = None,
        timeout: float = 20.0,
        transport: Transport | None = None,
        user_agent: str = UA,
        quota_hook: Callable[[str], None] | None = None,
    ) -> None:
        if not client_id:
            raise DFAuthError("invalid_client", "client_id 为空", hint="检查 MIRUKU_DIVINGFISH_CLIENT_ID")
        self.client_id = client_id
        self._secret = client_secret or ""
        self.requested_mode = mode
        self.scope = " ".join(scope) if isinstance(scope, (tuple, list)) else scope
        self.token_store = Path(token_store) if token_store else None
        self.timeout = timeout
        self.ua = user_agent
        self.quota_hook = quota_hook
        self._transport: Transport = transport or partial(_urllib_transport, timeout=timeout)
        self._discovery: dict[str, Any] | None = None
        self._discovery_at = 0.0
        self._cache: dict[str, Token] = {}
        self._lock = threading.RLock()
        self._load_persisted()

    # ------------------------------------------------------------------ 形态

    @property
    def client_mode(self) -> str:
        """实际使用的形态：显式指定优先，否则按「有没有 secret」在本地推断。"""
        if self.requested_mode in {"confidential", "public"}:
            return self.requested_mode
        return "confidential" if self._secret else "public"

    @property
    def has_secret(self) -> bool:
        """是否配了 `client_secret`；只回答「有没有」，不代表它有效。"""
        return bool(self._secret)

    def _auth_form(self) -> dict[str, str]:
        """按形态带凭据：机密必带，公开必不带。两者反了都是 401 `invalid_client`。"""
        form = {"client_id": self.client_id}
        if self.client_mode == "confidential":
            if not self._secret:
                raise DFAuthError(
                    "invalid_client",
                    "机密客户端缺少 client_secret",
                    hint="控制台「登记应用」与「生成 client_secret」是两个动作；未生成时所有请求 401",
                )
            form["client_secret"] = self._secret
        return form

    # ------------------------------------------------------------------ HTTP

    def _http(self, method: str, url: str, *, headers: Mapping[str, str] | None = None, body: bytes | None = None) -> tuple[int, Mapping[str, str], bytes]:
        """发一次请求，补上 UA 与 `Accept`；传输层可被 `transport` 参数替换（测试用）。"""
        hdrs = {"User-Agent": self.ua, "Accept": "application/json", **(headers or {})}
        return self._transport(url, method, hdrs, body)

    def discover(self, *, force: bool = False) -> dict[str, Any]:
        """读发现文档（只硬编码根地址），结果缓存 `DISCOVERY_TTL` 秒；`force=True` 跳过缓存。"""
        now = time.time()
        if not force and self._discovery and now - self._discovery_at < DISCOVERY_TTL:
            return self._discovery
        url = f"{AUTH_ROOT}/.well-known/openid-configuration"
        status, _, raw = self._http("GET", url)
        if status != 200:
            raise DFAuthError("discovery_failed", f"HTTP {status}", status=status, hint=url)
        doc = json.loads(raw.decode("utf-8"))
        missing = [k for k in ("issuer", "authorization_endpoint", "token_endpoint", "device_authorization_endpoint", "userinfo_endpoint", "revocation_endpoint") if k not in doc]
        if missing:
            raise DFAuthError("discovery_incomplete", f"缺少字段 {missing}", status=status)
        self._discovery, self._discovery_at = doc, now
        return doc

    @property
    def _token_endpoint(self) -> str:
        return str(self.discover()["token_endpoint"])

    # ------------------------------------------------------------------ 三种 grant

    def device_authorization(
        self,
        *,
        scope: str | None = None,
        subject_ref_value: str | None = None,
        binding_label: str | None = None,
    ) -> dict[str, Any]:
        """发起一次绑定，返回 `verification_uri_complete` / `user_code` / `interval`。

        `binding_label` 文档要求填写（形如 `QQ 11****14`）：设备码流程没有回调地址，
        同意页上那一行「绑定身份」是用户唯一能发现冒名绑定的地方。
        `subject_ref_value` 必须是 64 位小写十六进制，格式不对直接拒，不下发请求。
        """
        form = self._auth_form()
        form["scope"] = scope or self.scope
        if subject_ref_value:
            if len(subject_ref_value) != 64 or subject_ref_value.lower() != subject_ref_value:
                raise DFAuthError("invalid_request", "subject_ref 必须是小写十六进制 64 位 sha256")
            form["subject_ref"] = subject_ref_value
        if binding_label:
            form["binding_label"] = binding_label[:64]
        body = urllib.parse.urlencode(form).encode("utf-8")
        status, _, raw = self._http(
            "POST",
            str(self.discover()["device_authorization_endpoint"]),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=body,
        )
        payload = json.loads(raw.decode("utf-8") or "{}")
        if status != 200:
            raise DFAuthError(str(payload.get("error", f"http_{status}")), str(payload.get("error_description", "")), status)
        return payload

    def poll_device(self, device_code: str, *, interval: float = 5.0, timeout: float = 600.0) -> Token:
        """轮询设备码直到用户授权或超时。

        公开客户端必须走这一步：refresh token 只在换票响应里出现一次，错过就得重新绑定。
        `authorization_pending` 继续等，`slow_down` 与 429 各加 5 s——服务端说慢了就真的慢。
        """
        deadline = time.time() + timeout
        wait = max(1.0, interval)
        while time.time() < deadline:
            time.sleep(wait)
            form = self._auth_form()
            form["grant_type"] = "urn:ietf:params:oauth:grant-type:device_code"
            form["device_code"] = device_code
            try:
                return self._token_from(self._token_call(form))
            except DFAuthError as exc:
                if exc.error == "authorization_pending":
                    continue
                if exc.error == "slow_down":
                    wait += 5
                    continue
                raise
            except DFRateLimited:
                wait += 5
                continue
        raise DFAuthError("expired_token", "用户未在有效期内完成绑定")

    def bind(self, device_code: str, *, interval: float = 5.0, timeout: float = 600.0, subject: str = "") -> Token:
        """绑定并持久化 refresh token（仅公开客户端需要落盘）。"""
        token = self.poll_device(device_code, interval=interval, timeout=timeout)
        if self.client_mode == "public":
            if not token.refresh_token:
                raise DFAuthError("missing_refresh_token", "公开客户端未拿到 refresh token")
            self._store(subject or (token.sub and f"sub:{token.sub}") or "default", token)
        return token

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> Token:
        """授权码 + PKCE 换票。授权码 60 秒一次性，失败不要拿同一个 code 重发。"""
        form = self._auth_form()
        form.update(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            }
        )
        token = self._token_from(self._token_call(form))
        if token.refresh_token:
            self._store("default", token)
        return token

    def on_behalf_of(self, subject: str, *, scope: str | None = None) -> Token:
        """代用户换票，仅机密客户端。

        `subject` 是查找键，不是凭据：没授权过的 subject 一律回 `consent_required`，
        换不到票。
        """
        if self.client_mode != "confidential":
            raise DFAuthError("unauthorized_client", "公开客户端不能使用 on-behalf-of 换票", hint="改用设备码 + refresh token")
        form = self._auth_form()
        form.update(
            {
                "grant_type": "urn:diving-fish:params:oauth:grant-type:on-behalf-of",
                "subject": subject,
                "scope": scope or self.scope,
            }
        )
        return self._token_from(self._token_call(form))

    # ------------------------------------------------------------------ userinfo / revoke

    def userinfo(self, token: Token | None = None) -> dict[str, Any]:
        """读 userinfo；不给 token 时取 `default` 主体的缓存令牌。"""
        tok = token or self.token_for("default")
        status, _, raw = self._http(
            "GET",
            str(self.discover()["userinfo_endpoint"]),
            headers={"Authorization": f"Bearer {tok.access_token}"},
        )
        if status != 200:
            raise DFAPIError(status, raw.decode("utf-8", "replace")[:200])
        return json.loads(raw.decode("utf-8"))

    def revoke(self, token: str, *, hint: str = "refresh_token") -> None:
        """撤销令牌；200 / 204 都算成功，其余抛 `DFAPIError`。"""
        form = self._auth_form()
        form.update({"token": token, "token_type_hint": hint})
        body = urllib.parse.urlencode(form).encode("utf-8")
        status, _, raw = self._http(
            "POST",
            str(self.discover()["revocation_endpoint"]),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=body,
        )
        if status not in (200, 204):
            raise DFAPIError(status, raw.decode("utf-8", "replace")[:200])

    # ------------------------------------------------------------------ 查分器端点

    def api(
        self,
        path: str,
        *,
        base: str = "maimaidxprober",
        method: str = "GET",
        params: Mapping[str, Any] | None = None,
        body: Any = None,
        token: Token | None = None,
        extra_headers: Mapping[str, str] | None = None,
        retry_on_401: bool = True,
    ) -> Any:
        """调用查分器端点，把 HTTP 状态映射成可判定的异常。

        401 只在调用方允许时转成 `DFTokenExpired`（可清缓存重试一次），否则按普通
        `DFAPIError` 抛出；403 再分流成「缺 scope」与「未同意用户协议」两种，因为处理方式不同。
        `quota_hook` 在带令牌的调用上记一次配额（每用户 200/日、每应用 1000+20N/日）。
        """
        root = PROBER_BASE.get(base)
        if root is None:
            raise ValueError(f"未知游戏数据类别：{base}")
        url = root + path
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        headers = {"User-Agent": self.ua, "Accept": "application/json", **(extra_headers or {})}
        payload: bytes | None = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token.access_token}"
            if self.quota_hook is not None:
                self.quota_hook(path)     # 配额记账（每用户 200/日、每应用 1000+20N/日）

        status, _, raw = self._http(method, url, headers=headers, body=payload)
        if status == 200:
            return json.loads(raw.decode("utf-8")) if raw else None
        message = _message_of(raw)
        if status == 401 and retry_on_401 and token is not None:
            raise DFTokenExpired(401, message)
        if status == 401:
            raise DFAPIError(401, message)
        if status == 403:
            if "缺少权限" in message:
                raise DFScopeError("insufficient_scope", message, 403, hint="该 scope 未获批或用户未授权")
            if "用户协议" in message:
                raise DFAgreementError(403, message)
            raise DFAPIError(403, message)
        if status == 429:
            raise DFRateLimited(message)
        raise DFAPIError(status, message)

    # ------------------------------------------------------------------ 便捷封装

    def query_player(self, *, username: str | None = None, qq: str | None = None, b50: bool = True) -> dict[str, Any]:
        """b50 / b40 简略成绩，免认证端点。`username` 与 `qq` 给一个即可，两个都给时用 username。"""
        body: dict[str, Any] = {}
        if username:
            body["username"] = username
        elif qq:
            body["qq"] = str(qq)
        if b50:
            body["b50"] = "1"
        return self.api("/query/player", method="POST", body=body)

    def player_records(self, subject: str = "default", *, filters: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """全量成绩（maimai）；`filters` 原样进 query string。"""
        return self.call_as(subject, "/player/records", params=filters)

    def player_record(self, subject: str, music_ids: list[int]) -> dict[str, Any]:
        """按 `music_id` 批量查单曲成绩。"""
        return self.call_as(subject, "/player/record", method="POST", body={"music_id": music_ids})

    def player_profile(self, subject: str) -> dict[str, Any]:
        """查分器资料。

        注意：`/player/profile` 不在 Bearer 支持列表里（会返回 403 尚未登录），
        官方文档 §9 只保证 `/query/player`、`/player/records` 等接受 Bearer。
        所以这里改走 `/query/player`（scope: `prober.records.read`）。
        """
        return self.api("/query/player", method="POST", body={"b50": "1"}, token=self.token_for(subject))

    def chunithm_records(self, subject: str = "default", *, filters: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """中二节奏全量成绩；与 maimai 同一套端点，换 `base`。"""
        return self.call_as(subject, "/player/records", base="chunithmprober", params=filters)

    def update_records(self, subject: str, rows: list[dict[str, Any]]) -> Any:
        """批量上传 / 修改成绩。写操作，调用前先确认用户已同意。"""
        return self.call_as(subject, "/player/update_records", method="POST", body=rows)

    def update_record(self, subject: str, row: dict[str, Any]) -> Any:
        """上传 / 修改单条成绩。"""
        return self.call_as(subject, "/player/update_record", method="POST", body=row)

    def delete_records(self, subject: str) -> Any:
        """删除该用户全部 maimai 成绩（返回 `{"message": 删除条数}`）。

        破坏性操作，没有撤销：调用前必须确认用户明确要求，并留一份本地快照。
        """
        return self.call_as(subject, "/player/delete_records", method="DELETE")

    # ------------------------------------------------------------------ 公开数据

    def public(self, path: str, *, base: str = "maimaidxprober", etag: str | None = None) -> tuple[int, Any, str]:
        """免认证端点，返回 `(status, body, etag)`；304 时 body 为 `None`。

        `etag` 要原样回传到 `If-None-Match`：源站给的是弱校验（`W/"..."`），剥掉前缀就拿不到 304。
        """
        url = PROBER_BASE[base] + path
        headers = {"User-Agent": self.ua, "Accept": "application/json"}
        if etag:
            headers["If-None-Match"] = etag       # etag 自带双引号或 W/ 前缀，别自己加引号
        status, resp_headers, raw = self._http("GET", url, headers=headers)
        if status == 304:
            return 304, None, etag or ""
        if status != 200:
            raise DFAPIError(status, _message_of(raw))
        return 200, json.loads(raw.decode("utf-8")), resp_headers.get("etag", "") or resp_headers.get("ETag", "")


def fetch_public(
    path: str,
    *,
    base: str = "maimaidxprober",
    etag: str | None = None,
    timeout: float = 40.0,
    transport: Transport | None = None,
) -> tuple[int, Any, str]:
    """免认证端点抓取（不需要 client_id），返回 `(status, body, etag)`，304 时 `body=None`。

    `etag` 原样回传即可——源站给的是弱校验形如 `W/"69a9..."`，剥掉 `W/` 或引号就拿不到 304。
    `transport` 可替换，测试不必走网络。
    """
    url = PROBER_BASE[base] + path
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    fn = transport or partial(_urllib_transport, timeout=timeout)
    status, resp_headers, raw = fn(url, "GET", headers, None)
    if status == 304:
        return 304, None, etag or ""
    if status != 200:
        raise DFAPIError(status, _message_of(raw))
    out_etag = resp_headers.get("etag", "") or resp_headers.get("ETag", "")
    return 200, json.loads(raw.decode("utf-8")), out_etag
