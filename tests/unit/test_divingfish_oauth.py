"""水鱼 OAuth 客户端：PKCE、subject_ref、形态判定、设备码轮询、refresh 轮换、单飞与错误映射。

全程离线：transport 是注入的假实现，一次真实请求都不发。
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.parse
from pathlib import Path

import pytest

from miruku.adapters.divingfish_oauth import (
    ALL_SCOPES,
    DFAgreementError,
    DFAPIError,
    DFAuthError,
    DFRateLimited,
    DFScopeError,
    NotBound,
    OAuthClient,
    Token,
    pkce_pair,
    subject_ref,
)

DISCOVERY = {
    "issuer": "https://auth.diving-fish.com",
    "authorization_endpoint": "https://auth.diving-fish.com/oauth/authorize",
    "token_endpoint": "https://auth.diving-fish.com/oauth/token",
    "device_authorization_endpoint": "https://auth.diving-fish.com/oauth/device_authorization",
    "userinfo_endpoint": "https://auth.diving-fish.com/oauth/userinfo",
    "revocation_endpoint": "https://auth.diving-fish.com/oauth/revoke",
    "jwks_uri": "https://auth.diving-fish.com/.well-known/jwks.json",
    "scopes_supported": [*ALL_SCOPES, "email"],
}


def token_ok(**overrides) -> tuple[int, dict, bytes]:
    """构造一次成功的换票响应。"""
    payload = {
        "token_type": "Bearer",
        "access_token": "eyJ0eXAiOiJhdCtqd3QifQ.payload.signature",
        "expires_in": 900,
        "scope": "openid profile prober.records.read",
    }
    payload.update(overrides)
    return 200, {}, json.dumps(payload).encode("utf-8")


class Fake:
    """按 URL 路由的假传输层，并记录每次调用（用于断言「该带/不该带 secret」）。"""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.tokens: list[tuple[int, dict, bytes]] = []
        self.api: dict[str, list[tuple[int, dict, bytes]]] = {}
        self.delay = 0.0

    def __call__(self, url: str, method: str, headers: dict, body: bytes | None):
        form = {}
        if body:
            form = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode("utf-8")).items()}
        self.calls.append({"url": url, "method": method, "form": form, "headers": dict(headers)})
        if url.endswith("openid-configuration"):
            return 200, {}, json.dumps(DISCOVERY).encode("utf-8")
        if url.endswith("/oauth/token") or url.endswith("/oauth/device_authorization"):
            if self.delay:
                time.sleep(self.delay)
            return self.tokens.pop(0) if self.tokens else (400, {}, b'{"error":"invalid_grant"}')
        for suffix, queue in self.api.items():
            if suffix in url and queue:
                return queue.pop(0)
        return 404, {}, b'{"message":"not found"}'

    # 断言辅助 ---------------------------------------------------------------
    def token_calls(self) -> list[dict]:
        return [c for c in self.calls if c["url"].endswith("/oauth/token")]

    def device_calls(self) -> list[dict]:
        return [c for c in self.calls if c["url"].endswith("/oauth/device_authorization")]


def make_client(tmp_path: Path, fake: Fake, **kwargs) -> OAuthClient:
    """用假 transport 造客户端，令牌落临时目录。"""
    params = dict(client_id="62ddc7b88ed5c7338dfc53fcf2df18e2", transport=fake, token_store=tmp_path / "tok.json")
    params.update(kwargs)
    return OAuthClient(**params)


# --------------------------------------------------------------------------- 基础


def test_pkce_pair_is_s256_urlsafe_without_padding():
    """PKCE 用 S256：verifier 43–96 字符，challenge 是去掉 padding 的 urlsafe base64。"""
    verifier, challenge = pkce_pair()
    assert 43 <= len(verifier) <= 96
    expected = hashlib.sha256(verifier.encode("ascii")).digest()
    import base64

    assert challenge == base64.urlsafe_b64encode(expected).decode().rstrip("=")
    assert "=" not in challenge


def test_subject_ref_matches_spec():
    """subject_ref 是 sha256(client_id:qq) 的十六进制；换 client_id 必须变。"""
    client_id, qq = "62ddc7b88ed5c7338dfc53fcf2df18e2", "123456"
    assert subject_ref(client_id, qq) == hashlib.sha256(f"{client_id}:{qq}".encode()).hexdigest()
    assert len(subject_ref(client_id, qq)) == 64
    # 混入 client_id：换应用即换标识
    assert subject_ref("other", qq) != subject_ref(client_id, qq)


def test_mode_auto_follows_secret():
    """有 secret 推断 confidential，没有推断 public；显式 mode 覆盖推断。"""
    assert OAuthClient("abc", "").client_mode == "public"
    assert OAuthClient("abc", "s3cret").client_mode == "confidential"
    assert OAuthClient("abc", "s3cret", mode="public").client_mode == "public"


# --------------------------------------------------------------------------- 形态与凭据


def test_public_client_never_sends_secret(tmp_path):
    """public 形态绝不带 client_secret，标签与 subject_ref 按规范填。"""
    fake = Fake()
    fake.tokens = [
        (200, {}, json.dumps({"device_code": "dc", "user_code": "BCDF-GHJK", "interval": 1, "expires_in": 600,
                              "verification_uri": "https://auth.diving-fish.com/device",
                              "verification_uri_complete": "https://auth.diving-fish.com/device?user_code=BCDF-GHJK"}).encode()),
    ]
    client = make_client(tmp_path, fake, client_secret="")
    client.device_authorization(binding_label="QQ 11****14", subject_ref_value=subject_ref(client.client_id, "1114"))
    call = fake.device_calls()[0]
    assert "client_secret" not in call["form"]
    assert call["form"]["client_id"] == client.client_id
    assert call["form"]["binding_label"] == "QQ 11****14"
    assert len(call["form"]["subject_ref"]) == 64


def test_confidential_without_secret_fails_locally_without_request(tmp_path):
    """confidential 缺 secret 时本地报错，不发请求：别把 401 打到线上。"""
    fake = Fake()
    client = make_client(tmp_path, fake, client_secret="", mode="confidential")
    with pytest.raises(DFAuthError) as exc:
        client.device_authorization()
    assert exc.value.error == "invalid_client"
    assert "生成" in exc.value.hint
    assert fake.calls == []          # 不联网就报错，别把 401 打到线上


def test_confidential_sends_secret(tmp_path):
    """confidential 形态带 secret，grant_type 与 subject=qq:… 按规范拼。"""
    fake = Fake()
    fake.tokens = [token_ok(access_token="at-1")]
    client = make_client(tmp_path, fake, client_secret="s3cret", mode="confidential")
    token = client.on_behalf_of("qq:123456")
    call = fake.token_calls()[0]
    assert call["form"]["client_secret"] == "s3cret"
    assert call["form"]["grant_type"] == "urn:diving-fish:params:oauth:grant-type:on-behalf-of"
    assert call["form"]["subject"] == "qq:123456"
    assert token.access_token == "at-1"


# --------------------------------------------------------------------------- 绑定与轮换


def test_device_poll_persists_refresh_token(tmp_path):
    """设备码换到的 refresh token 立刻落盘，按 subject 分条存。"""
    fake = Fake()
    fake.tokens = [
        token_ok(access_token="at-bind", expires_in=900, refresh_token="rt-1", sub="12345"),
    ]
    client = make_client(tmp_path, fake)
    token = client.poll_device("dc", interval=0.01)
    assert token.refresh_token == "rt-1"
    client.save("sub:12345", token)
    stored = json.loads((tmp_path / "tok.json").read_text(encoding="utf-8"))
    assert stored["items"]["sub:12345"]["refresh_token"] == "rt-1"
    assert stored["mode"] == "public"


def test_refresh_rotates_and_persists_before_use(tmp_path):
    """refresh 轮换后先落盘再使用：新 token 丢了会被判定重放，整链吊销。"""
    fake = Fake()
    store = tmp_path / "tok.json"
    store.write_text(json.dumps({"mode": "public", "client_id": "x",
                                 "items": {"sub:1": {"access_token": "old", "refresh_token": "rt-1",
                                                     "expires_at": 0, "scope": "prober.records.read"}}}),
                     encoding="utf-8")
    fake.tokens = [token_ok(access_token="at-new", expires_in=900, refresh_token="rt-2")]
    client = make_client(tmp_path, fake)
    token = client.token_for("sub:1")
    assert token.access_token == "at-new"
    assert fake.token_calls()[0]["form"]["refresh_token"] == "rt-1"
    assert fake.token_calls()[0]["form"]["grant_type"] == "refresh_token"
    stored = json.loads(store.read_text(encoding="utf-8"))
    assert stored["items"]["sub:1"]["refresh_token"] == "rt-2"   # 已轮换并落盘


def test_public_token_for_without_binding_raises_notbound(tmp_path):
    """没有绑定时取票抛 NotBound，不返回空 token。"""
    client = make_client(tmp_path, Fake())
    with pytest.raises(NotBound):
        client.token_for("qq:999")


def test_on_behalf_of_rejected_for_public(tmp_path):
    """public 形态不允许 on-behalf-of，直接 unauthorized_client。"""
    client = make_client(tmp_path, Fake())
    with pytest.raises(DFAuthError) as exc:
        client.on_behalf_of("qq:1")
    assert exc.value.error == "unauthorized_client"


def test_single_flight_refresh(tmp_path):
    """两个线程同时刷新只能发生一次：复用旧 refresh 会吊销整链。"""
    fake = Fake()
    fake.delay = 0.05
    store = tmp_path / "tok.json"
    store.write_text(json.dumps({"items": {"sub:1": {"access_token": "old", "refresh_token": "rt-1", "expires_at": 0}}}),
                     encoding="utf-8")
    fake.tokens = [token_ok(access_token="at-new", expires_in=900, refresh_token="rt-2")]
    client = make_client(tmp_path, fake)

    results: list[str] = []

    def work() -> None:
        results.append(client.token_for("sub:1").access_token)

    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == ["at-new", "at-new"]
    assert len(fake.token_calls()) == 1


# --------------------------------------------------------------------------- 错误映射


def test_consent_required_maps_to_notbound(tmp_path):
    """consent_required 映射为 NotBound：用户还没同意授权。"""
    fake = Fake()
    fake.tokens = [(400, {}, b'{"error":"consent_required"}')]
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential")
    with pytest.raises(NotBound):
        client.on_behalf_of("qq:1")


def test_slow_down_maps_to_rate_limited(tmp_path):
    """slow_down 映射为限流，交给调用方退避重试。"""
    fake = Fake()
    fake.tokens = [(429, {}, b'{"error":"slow_down"}')]
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential")
    with pytest.raises(DFRateLimited):
        client.on_behalf_of("qq:1")


def test_api_403_scope_vs_agreement(tmp_path):
    """403 按报文分两类：缺 scope 与未同意协议，处理方式不同。"""
    fake = Fake()
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential")
    fake.tokens = [token_ok(access_token="at"), token_ok(access_token="at2")]
    fake.api = {
        "/player/records": [
            (403, {}, json.dumps({"status": "error", "message": "access token 缺少权限：prober.records.write"}).encode()),
            (403, {}, json.dumps({"status": "error", "message": "该用户未同意用户协议"}).encode()),
        ]
    }
    token = client.token_for("qq:1")
    with pytest.raises(DFScopeError):
        client.api("/player/records", token=token)
    with pytest.raises(DFAgreementError):
        client.api("/player/records", token=token)


def test_401_retries_exactly_once(tmp_path):
    """401 只重新取票一次，不无限重试。"""
    fake = Fake()
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential")
    fake.tokens = [token_ok(access_token="at-1"), token_ok(access_token="at-2")]
    fake.api = {
        "/player/records": [
            (401, {}, b'{"status":"error","message":"token expired"}'),
            (200, {}, json.dumps({"rating": 15000, "records": []}).encode()),
        ]
    }
    data = client.call_as("qq:1", "/player/records")
    assert data["rating"] == 15000
    assert len([c for c in fake.calls if "/player/records" in c["url"]]) == 2
    assert len(fake.token_calls()) == 2        # 换票 1 次 + 401 后重取 1 次


def test_401_twice_is_not_looped(tmp_path):
    """连续两次 401 直接抛错，不再重试。"""
    fake = Fake()
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential")
    fake.tokens = [token_ok(access_token="at-1"), token_ok(access_token="at-2")]
    fake.api = {"/player/records": [(401, {}, b'{"message":"x"}'), (401, {}, b'{"message":"y"}')]}
    with pytest.raises(DFAPIError):
        client.call_as("qq:1", "/player/records")
    assert len([c for c in fake.calls if "/player/records" in c["url"]]) == 2


# --------------------------------------------------------------------------- 发现 / 探测 / 公开数据


def test_discovery_parses_and_caches(tmp_path):
    """discovery 文档解析一次并缓存，重复调用不重复请求。"""
    fake = Fake()
    client = make_client(tmp_path, fake)
    doc = client.discover()
    assert doc["issuer"] == "https://auth.diving-fish.com"
    client.discover()
    assert len([c for c in fake.calls if "openid-configuration" in c["url"]]) == 1


def test_probe_infers_confidential_from_invalid_client(tmp_path):
    """探测到 invalid_client 推断为 confidential 或已停用，并标与配置不一致。"""
    fake = Fake()
    fake.tokens = [(401, {}, b'{"error":"invalid_client","error_description":"client authentication failed"}')]
    client = make_client(tmp_path, fake)       # 本地判定 public
    result = client.probe_client_type()
    assert result["error"] == "invalid_client"
    assert result["inferred_mode"] == "confidential_or_disabled"
    assert result["consistent"] is False


def test_probe_infers_public_from_invalid_grant(tmp_path):
    """探测到 invalid_grant 推断为 public，与配置一致。"""
    fake = Fake()
    fake.tokens = [(400, {}, b'{"error":"invalid_grant"}')]
    client = make_client(tmp_path, fake)
    result = client.probe_client_type()
    assert result["inferred_mode"] == "public"
    assert result["consistent"] is True


def test_quota_hook_only_for_authenticated_calls(tmp_path):
    """配额只统计带令牌的用户数据调用；免认证 b50 不计入每日 200 次。"""
    fake = Fake()
    hits: list[str] = []
    client = make_client(tmp_path, fake, client_secret="s", mode="confidential", quota_hook=hits.append)
    fake.tokens = [token_ok(access_token="at")]
    fake.api = {
        "/player/records": [(200, {}, json.dumps({"rating": 1, "records": []}).encode())],
        "/query/player": [(200, {}, json.dumps({"rating": 1}).encode())],
    }
    client.call_as("qq:1", "/player/records")
    assert hits == ["/player/records"]
    client.query_player(username="someone")
    assert hits == ["/player/records"]          # 免认证端点不记账


def test_token_fresh_helper():
    """fresh() 留提前量，临近过期即视为不新鲜；scope 按空格切分判断。"""
    assert not Token(access_token="x", expires_at=time.time() + 10).fresh()
    assert Token(access_token="x", expires_at=time.time() + 600).fresh()
    assert Token(access_token="x", scope="a b").has("b")
