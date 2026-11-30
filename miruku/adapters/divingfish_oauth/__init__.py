"""水鱼账号 OAuth 适配器。`Developer-Token` 已废弃，2027-01-01 后一律 410 Gone。

接口文档：<https://maimai.diving-fish.com/manual/docs/developer/oauth-api-document>。

两种客户端形态，认证方式按控制台登记值严格比对：少传或多传 `client_secret` 都是
401 `invalid_client`（不是「多余参数被忽略」）。

- `confidential`（控制台「由你自己部署运行」）：换票必须带 `client_secret`，
  用户身份用 `subject` 换票（on-behalf-of），本地不存任何用户令牌；
- `public`（控制台「分发给用户各自部署」）：没有 `client_secret`，
  设备码绑定后靠 refresh token 续期，必须为每位用户各存一把 refresh token。

`mode="auto"` 只在本地判定：有 secret 视为 confidential，没有视为 public，不发探测请求。
真机上是哪一种，用 `probe_client_type()` 或 `uv run python scripts/df_sync.py doctor`
确认，不靠猜。`miruku` 命令里没有 `df` 子命令，别照着旧说明敲。

安全约定：
- `client_secret` 只从环境变量读，不打印、不入库；
- refresh token 落盘到 `data/secrets/`（已 gitignore），先写临时文件再 `os.replace`；
- 日志与异常里 token 一律脱敏（前 6 后 4）。
"""

from __future__ import annotations

from .flow import (
    ALL_SCOPES,
    AUTH_ROOT,
    DISCOVERY_TTL,
    PROBER_BASE,
    READ_SCOPES,
    UA,
    OAuthClient,
    Transport,
    _urllib_transport,
    fetch_public,
    mask,
    pkce_pair,
    subject_ref,
)
from .token import (
    SKEW,
    DFAgreementError,
    DFAPIError,
    DFAuthError,
    DFError,
    DFNetworkError,
    DFRateLimited,
    DFScopeError,
    DFTokenExpired,
    NotBound,
    Token,
    _message_of,
)
