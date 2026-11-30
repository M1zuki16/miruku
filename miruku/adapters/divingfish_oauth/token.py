"""水鱼 OAuth 令牌：异常映射、令牌模型、刷新与缓存、单飞、持久化（包内实现）。

保证：换票错误在这层收敛成固定几种异常，调用方按类型分支，不必读错误字符串；
令牌先落盘再返回，refresh token 轮换过程中断电也不会丢链。
不负责：不拼业务请求（`flow.py`）、不定重试策略（`call_as` 只对 401 重试一次）。

`data/secrets/` 下那份文件写坏了就得重新绑定，所以写入用临时文件 + `os.replace`。
"""

from __future__ import annotations

import contextlib
import json
import os
import time
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# 换票路径的 access token 只有 5 分钟；提前 30 秒判过期，避免请求发出时刚好失效
SKEW = 30.0


# --------------------------------------------------------------------------- 异常


class DFError(Exception):
    """水鱼接入相关错误的基类。"""


class DFNetworkError(DFError):
    """网络层失败（超时、DNS、TLS）。可重试。"""


class DFAuthError(DFError):
    """授权服务器返回的错误（4xx）。`hint` 是给人看的下一步动作，不是日志。"""

    def __init__(self, error: str, description: str = "", status: int = 0, hint: str = ""):
        self.error = error
        self.description = description
        self.status = status
        self.hint = hint
        super().__init__(f"{error}: {description}" if description else error)


class DFScopeError(DFAuthError):
    """scope 不足：要么应用没获批这个 scope，要么用户没授权。两种都要去控制台看。"""


class DFRateLimited(DFError):
    """429 / `slow_down`：必须退避。立刻重试只会把等待时间拉长。"""


class NotBound(DFError):
    """该用户尚未授权本应用（`consent_required`）。

    文档刻意让「未授权」与「用户不存在」返回同一个错误，所以文案上也不区分：
    分开写就等于给了一个探测账号是否存在的小接口。
    """


class DFAPIError(DFError):
    """查分器端点返回错误；`status` 与 `message` 原样保留，便于对照接口文档。"""

    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(f"{status}: {message}")


class DFTokenExpired(DFAPIError):
    """401：令牌失效，调用方可以清缓存重取一次。只一次，不循环。"""


class DFAgreementError(DFAPIError):
    """403：用户没同意查分器用户协议。重试无用，得用户自己去点同意。"""


# --------------------------------------------------------------------------- 错误响应


def _message_of(raw: bytes) -> str:
    """从错误响应里取一句能读的说明：优先 `message`，其次 `error_description`、`error`。

    不是 JSON 就按 UTF-8 宽松解码取前 200 字节——错误响应本身也可能坏掉，此时不能再抛。
    """
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return raw.decode("utf-8", "replace")[:200]
    if isinstance(payload, dict):
        return str(payload.get("message") or payload.get("error_description") or payload.get("error") or payload)[:300]
    return str(payload)[:300]


# --------------------------------------------------------------------------- 令牌


@dataclass
class Token:
    """一次换票得到的令牌；`expires_at` 是绝对时间戳（不是剩余秒数）。"""

    access_token: str
    expires_at: float = 0.0
    scope: str = ""
    refresh_token: str = ""
    sub: str = ""
    token_type: str = "Bearer"

    @property
    def scopes(self) -> set[str]:
        """把空格分隔的 `scope` 拆成集合；空串得到空集。"""
        return set(self.scope.split()) if self.scope else set()

    def remaining(self, now: float | None = None) -> float:
        """剩余有效秒数；`now` 只用于测试注入，缺省取当前时间。"""
        return self.expires_at - (time.time() if now is None else now)

    def fresh(self, skew: float = SKEW) -> bool:
        """是否还能用：有令牌且剩余时间大于 skew。"""
        return bool(self.access_token) and self.remaining() > skew

    def has(self, scope: str) -> bool:
        """是否含某个 scope。"""
        return scope in self.scopes

    def has_any(self, *scopes: str) -> bool:
        """是否含其中任意一个 scope（用于「读权限给哪个都行」的调用）。"""
        return bool(self.scopes.intersection(scopes))

    def to_json(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "expires_at": self.expires_at,
            "scope": self.scope,
            "refresh_token": self.refresh_token,
            "sub": self.sub,
            "token_type": self.token_type,
        }

    @classmethod
    def from_json(cls, raw: Mapping[str, Any]) -> Token:
        return cls(
            access_token=str(raw.get("access_token", "")),
            expires_at=float(raw.get("expires_at", 0) or 0),
            scope=str(raw.get("scope", "")),
            refresh_token=str(raw.get("refresh_token", "")),
            sub=str(raw.get("sub", "")),
            token_type=str(raw.get("token_type", "Bearer")),
        )


class _TokenMixin:
    """令牌端点、刷新、缓存与单飞、持久化、形态探测。混入 `OAuthClient`，实例状态仍由客户端持有。"""

    # ------------------------------------------------------------------ 令牌端点

    def _token_call(self, form: Mapping[str, str]) -> dict[str, Any]:
        """打令牌端点，把响应里的 `error` 映射成固定异常。

        200 才返回 payload；其余按错误码分支，认不出的归 `DFAuthError`（带原始 error 与 status）。
        """
        body = urllib.parse.urlencode(dict(form)).encode("utf-8")
        status, _, raw = self._http(
            "POST",
            self._token_endpoint,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=body,
        )
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            payload = {"raw": raw[:200].decode("utf-8", "replace")}
        if status == 200:
            return payload
        error = str(payload.get("error", f"http_{status}"))
        desc = str(payload.get("error_description", payload.get("raw", "")))
        if status == 429 or error == "slow_down":
            raise DFRateLimited(f"换票被限流（{error}）；按响应间隔退避，禁止立刻重试")
        if error == "consent_required":
            raise NotBound("该用户未授权本应用，或其账号未与给定标识绑定")
        if error == "invalid_scope":
            raise DFScopeError(error, desc, status, hint="该 scope 不在应用已获批准范围，去控制台核对勾选")
        if error == "invalid_client":
            raise DFAuthError(
                error, desc, status,
                hint="控制台确认部署形态：机密必须带 client_secret、公开必须不带；secret 未生成时一律 401",
            )
        if error in {"unauthorized_client"} and "profile is incomplete" in desc:
            raise DFAuthError(error, desc, status, hint="应用信息未补全，去控制台补全")
        raise DFAuthError(error, desc, status)

    def _token_from(self, payload: Mapping[str, Any]) -> Token:
        """把换票响应转成 `Token`；`expires_in` 缺省按 900 秒算。"""
        expires_in = float(payload.get("expires_in", 900) or 900)
        return Token(
            access_token=str(payload.get("access_token", "")),
            expires_at=time.time() + expires_in,
            scope=str(payload.get("scope", "")),
            refresh_token=str(payload.get("refresh_token", "")),
            sub=str(payload.get("sub", "")),
            token_type=str(payload.get("token_type", "Bearer")),
        )

    # ------------------------------------------------------------------ 刷新

    def refresh(self, refresh_token: str) -> Token:
        """刷新令牌。服务端强制轮换：新令牌要先落盘再使用，旧的立即作废。"""
        form = self._auth_form()
        form.update({"grant_type": "refresh_token", "refresh_token": refresh_token})
        return self._token_from(self._token_call(form))

    # ------------------------------------------------------------------ 令牌缓存

    def token_for(self, subject: str) -> Token:
        """取代表某用户的令牌；缓存到过期前 30 秒。

        持锁调上游，是为了「单飞」：并发刷新会把 refresh token 链踩断，前面刷出来的令牌立刻作废。
        """
        with self._lock:
            cached = self._cache.get(subject)
            if cached and cached.fresh():
                return cached

            if self.client_mode == "confidential":
                token = self.on_behalf_of(subject)
                self._cache[subject] = token
                return token

            stored = self._cache.get(subject)
            if not stored or not stored.refresh_token:
                raise NotBound(f"{subject} 尚未绑定（本地无 refresh token）")
            token = self.refresh(stored.refresh_token)   # 旧 refresh 立刻作废
            token.sub = token.sub or stored.sub
            self._store(subject, token)                  # 先落盘，再返回
            self._cache[subject] = token
            return token

    def save(self, subject: str, token: Token) -> None:
        """显式落盘一个令牌（绑定完成、手工导入时用）。"""
        self._store(subject, token)

    # ------------------------------------------------------------------ 持久化

    def _load_persisted(self) -> None:
        """启动时读回令牌文件；文件缺失或不是合法 JSON 就当没有，不阻塞启动。"""
        if not self.token_store or not self.token_store.exists():
            return
        try:
            raw = json.loads(self.token_store.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        for subject, item in (raw.get("items") or {}).items():
            self._cache[subject] = Token.from_json(item)

    def _store(self, subject: str, token: Token) -> None:
        """写令牌文件：先写 `.tmp`，`chmod 600`，再 `os.replace` 原子替换。

        直接覆盖原文件的话，写到一半崩掉就是一个既读不出旧令牌、也不是合法 JSON 的文件，
        用户只能重新绑定。
        """
        self._cache[subject] = token
        if not self.token_store:
            return
        with self._lock:
            payload: dict[str, Any] = {"mode": self.client_mode, "client_id": self.client_id, "items": {}}
            if self.token_store.exists():
                with contextlib.suppress(json.JSONDecodeError, OSError):
                    payload.update(json.loads(self.token_store.read_text(encoding="utf-8")))
            payload["mode"] = self.client_mode
            payload["client_id"] = self.client_id
            items = payload.setdefault("items", {})
            items[subject] = token.to_json()
            self.token_store.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.token_store.with_suffix(self.token_store.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            # 仅本人可读写；Windows 上由 ACL 兜底，chmod 失败不阻断写入
            with contextlib.suppress(OSError):
                os.chmod(tmp, 0o600)
            os.replace(tmp, self.token_store)  # 原子替换：崩在半途也不会留下坏文件

    # ------------------------------------------------------------------ 401 重试

    def call_as(self, subject: str, path: str, **kwargs: Any) -> Any:
        """带某用户的令牌调用；401 时清缓存重取一次，再失败就抛出。

        只重试一次是刻意的：401 连续两次说明问题不在「令牌过期」，再循环只是把同一个错误打多遍。
        """
        token = self.token_for(subject)
        try:
            return self.api(path, token=token, **kwargs)
        except DFTokenExpired:
            with self._lock:
                self._cache.pop(subject, None)
            return self.api(path, token=self.token_for(subject), retry_on_401=False, **kwargs)

    # ------------------------------------------------------------------ 形态探测

    def probe_client_type(self) -> dict[str, Any]:
        """只发一次换票请求（故意用无效 refresh token），不产生绑定、不签发令牌。

        用错误码反推登记形态：公开客户端不带 secret 也能过客户端认证，得到 `invalid_grant`；
        机密客户端不带 secret 会被拒成 `invalid_client`。
        """
        form = {"grant_type": "refresh_token", "refresh_token": "miruku-probe-invalid", "client_id": self.client_id}
        if self.client_mode == "confidential":
            form["client_secret"] = self._secret
        try:
            status, _, raw = self._http(
                "POST",
                self._token_endpoint,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                body=urllib.parse.urlencode(form).encode("utf-8"),
            )
        except DFNetworkError as exc:
            return {"ok": False, "network_error": str(exc)}
        payload: dict[str, Any] = {}
        with contextlib.suppress(json.JSONDecodeError):
            payload = json.loads(raw.decode("utf-8") or "{}")
        error = str(payload.get("error", "")) or f"http_{status}"
        description = str(payload.get("error_description", ""))
        inferred = "unknown"
        if error == "invalid_grant":
            inferred = "public" if self.client_mode == "public" else "confidential"
        elif error == "invalid_client":
            # 没带 secret 仍被拒：该 client 不可能以 none 认证（即不是公开客户端）。
            # 也可能是应用被停用或信息没补全，所以结论只给到「机密或已停用」。
            inferred = "confidential_or_disabled" if not self.has_secret else "unknown"
        return {
            "ok": True,
            "http_status": status,
            "error": error,
            "error_description": description,
            "inferred_mode": inferred,
            "local_mode": self.client_mode,
            "consistent": inferred in {"unknown", self.client_mode},
        }
