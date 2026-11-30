"""水鱼 OAuth 授权码 + PKCE 绑定，本机回环回调，公开客户端。

前置：应用登记的回调必须是 `http://127.0.0.1/callback`，本机 80 端口可用；`--external-id` 必填。
产物：refresh token 以 `ref:<sha256>` 存 `data/secrets/`（已 gitignore），明文不出本机。
幂等：同一 subject 重复绑定覆盖同一条记录，不新增。
失败：回调超时（`--timeout`）或换票失败时退出码非 0，token 不落盘。
用法：
    uv run python -u scripts/df_authcode_bind.py --external-id 10000 --label "QQ 10****00"

流程：起回调服务 → 打印授权 URL → 浏览器登录并同意 → 换票 → 落盘。

"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.adapters.divingfish_oauth import OAuthClient, pkce_pair, subject_ref  # noqa: E402
from miruku.config import get_settings  # noqa: E402

RESULT: dict = {}
DONE = threading.Event()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        q = parse_qs(urlparse(self.path).query)
        if "code" not in q and "error" not in q:
            # 忽略 favicon 等无关请求，避免提前结束等待
            self.send_response(204)
            self.end_headers()
            return
        RESULT.update({k: v[0] for k, v in q.items()})
        body = "<html><meta charset='utf-8'><body>授权完成，可以关闭此页面。</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))
        DONE.set()

    def log_message(self, *args) -> None:  # 静默：BaseHTTPRequestHandler 默认把每个请求打到 stderr，会盖住授权 URL
        return


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--external-id", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--timeout", type=float, default=600)
    # 必须与应用控制台登记的 redirect_uri 完全一致（用户提供：http://127.0.0.1:8000/）
    ap.add_argument("--redirect-url", default="http://127.0.0.1:8000/")
    args = ap.parse_args()

    s = get_settings()
    redirect_uri = args.redirect_url
    parsed = urlparse(redirect_uri)
    listen_host = parsed.hostname or "127.0.0.1"
    listen_port = parsed.port or (443 if parsed.scheme == "https" else 80)
    verifier, challenge = pkce_pair()
    state = f"miruku-{int(time.time())}"
    client = OAuthClient(
        s.divingfish_client_id, s.divingfish_client_secret,
        mode=s.divingfish_client_mode, token_store=s.divingfish_token_store,
    )
    doc = client.discover()
    params = {
        "response_type": "code",
        "client_id": s.divingfish_client_id,
        "redirect_uri": redirect_uri,
        "scope": s.divingfish_scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = f"{doc['authorization_endpoint']}?{urlencode(params)}"
    subj = f"ref:{subject_ref(s.divingfish_client_id, args.external_id)}"

    httpd = HTTPServer((listen_host, listen_port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print("\n=== 请在浏览器打开并同意授权 ===", flush=True)
    print(url, flush=True)
    print(f"\n绑定身份：{args.label or args.external_id}  subject={subj}", flush=True)
    try:
        ok = DONE.wait(timeout=args.timeout)
    finally:
        httpd.shutdown()
    if not ok:
        print(json.dumps({"ok": False, "stage": "timeout"}, ensure_ascii=False))
        return 2
    if RESULT.get("error"):
        print(json.dumps({"ok": False, "stage": "authorize", "error": RESULT}, ensure_ascii=False))
        return 3
    if RESULT.get("state") != state:
        print(json.dumps({"ok": False, "stage": "state_mismatch"}, ensure_ascii=False))
        return 4

    token = client.exchange_code(code=RESULT["code"], code_verifier=verifier, redirect_uri=redirect_uri)
    client.save(subj, token)
    print(json.dumps({
        "ok": True,
        "subject": subj,
        "scopes": sorted(getattr(token, "scopes", []) if not callable(getattr(token, "scopes", None)) else token.scopes()),
        "expires_in": round(token.remaining()),
        "token_store": str(s.divingfish_token_store),
        "has_refresh": bool(token.refresh_token),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
