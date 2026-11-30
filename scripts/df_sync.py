"""水鱼（Diving-Fish）数据同步与自检 CLI。

前置：`stats` / `b50` / `upload` 需要 OAuth 绑定（先跑 `scripts/df_authcode_bind.py`）；
      `music`、`ranking`、`check` 只走公开接口。
产物：只写 `df_*` 表，不碰 `songs` / `sheets`；配额按端点累计在库里。
幂等：`music` 带 ETag（304 跳过）、`stats` upsert、`ranking` 整表替换、`check` 只比对。
失败：401 / 429 / slow_down 有分类与重试上限；`upload` 默认只预览，带 `--confirm` 才写。
曲库（songs/sheets）的增量同步见 `miruku/store/sync.py`，入口是 `scripts/load_detail_tables.py`。
用法：
    uv run python scripts/df_sync.py music      # 曲目
    uv run python scripts/df_sync.py stats      # 谱面统计 + 等级汇总
    uv run python scripts/df_sync.py ranking    # 公开 rating 榜（整表替换）
    uv run python scripts/df_sync.py all        # 以上三个
    uv run python scripts/df_sync.py check      # 与源逐 id 比对 + 计数
    uv run python scripts/df_sync.py doctor     # OAuth 凭据与形态自检，不发绑定

"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.adapters.divingfish_oauth import (  # noqa: E402
    ALL_SCOPES,
    NotBound,
    OAuthClient,
    fetch_public,
    subject_ref,
)
from miruku.config import get_settings  # noqa: E402
from miruku.store import df_merge  # noqa: E402
from miruku.store import divingfish as df  # noqa: E402


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    df.init_schema(conn)
    return conn


def sync_music(conn: sqlite3.Connection, *, force: bool = False) -> dict:
    meta = df.get_snapshot_meta(conn, "music") or {}
    status, payload, etag = fetch_public("/music_data", etag=None if force else meta.get("etag") or None)
    if status == 304:
        return {"what": "music", "status": "304 cached", "rows": meta.get("row_count", 0), "etag": meta.get("etag")}
    n = df.upsert_music(conn, payload)
    df.set_snapshot_meta(conn, "music", etag=etag, payload=payload, row_count=n)
    return {"what": "music", "status": "200", "rows": n, "etag": etag}


def sync_stats(conn: sqlite3.Connection, *, force: bool = False) -> dict:
    meta = df.get_snapshot_meta(conn, "chart_stats") or {}
    status, payload, etag = fetch_public("/chart_stats", etag=None if force else meta.get("etag") or None)
    if status == 304:
        return {"what": "chart_stats", "status": "304 cached", "etag": meta.get("etag")}
    charts, diffs = df.upsert_chart_stats(conn, payload)
    df.set_snapshot_meta(conn, "chart_stats", etag=etag, payload=payload, row_count=charts)
    return {"what": "chart_stats", "status": "200", "chart_rows": charts, "diff_rows": diffs, "etag": etag}


def sync_ranking(conn: sqlite3.Connection) -> dict:
    status, payload, _ = fetch_public("/rating_ranking")
    if status != 200:
        return {"what": "rating_ranking", "status": status}
    n = df.replace_ranking(conn, payload)
    df.set_snapshot_meta(conn, "rating_ranking", row_count=n, payload={"n": n})
    return {"what": "rating_ranking", "status": "200", "rows": n}


def check(conn: sqlite3.Connection) -> dict:
    _, payload, etag = fetch_public("/music_data")
    diff = df.diff_music(conn, payload)
    local_songs = conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0] if _has_table(conn, "songs") else None
    out = {
        "what": "check",
        "counts": df.counts(conn),
        "source_music": {"rows": len(payload), "etag": etag, "unique": len({(s.get("id"), s.get("type")) for s in payload})},
        "diff": diff,
        "local_songs_table": local_songs,
        "meta": {k: df.get_snapshot_meta(conn, k) for k in ("music", "chart_stats", "rating_ranking")},
    }
    if local_songs is not None:
        out["note"] = (
            f"本地 songs={local_songs}，水鱼 music_data={len(payload)}：源只发**现行版本**曲目，"
            "差值属正常 drift，不得据此删主表数据"
        )
    return out


def conflicts_cmd(conn: sqlite3.Connection, limit: int = 50) -> dict:
    """定数冲突统计：水鱼 ds vs KB 国服有效值 / 日服基线。"""
    rep = df_merge.report(conn, limit=limit)
    rep["what"] = "conflicts"
    return rep


def _client(s, *, conn: sqlite3.Connection | None = None) -> OAuthClient:
    hook = (lambda path: df.log_quota(conn, path)) if conn is not None else None
    return OAuthClient(
        s.divingfish_client_id,
        s.divingfish_client_secret,
        mode=s.divingfish_client_mode,
        scope=s.divingfish_scope,
        token_store=s.divingfish_token_store,
        quota_hook=hook,
    )


def bind_cmd(args) -> dict:
    """设备码绑定：打印验证链接 → 轮询 → （公开客户端）落盘 refresh token。"""
    s = get_settings()
    if not s.divingfish_client_id:
        return {"ok": False, "error": "未配置 MIRUKU_DIVINGFISH_CLIENT_ID"}
    client = _client(s)
    ref = subject_ref(client.client_id, args.external_id) if args.external_id else None
    label = args.label or (f"user {args.external_id[-4:]}" if args.external_id else "")
    try:
        device = client.device_authorization(scope=args.scope or None, subject_ref_value=ref, binding_label=label or None)
    except Exception as exc:  # noqa: BLE001 - CLI 要给出人话
        return {"ok": False, "stage": "device_authorization", "error": f"{type(exc).__name__}: {exc}", "mode": client.client_mode}
    print(f"\n打开链接完成授权（10 分钟内有效）：\n  {device.get('verification_uri_complete') or device.get('verification_uri')}")
    print(f"用户码：{device.get('user_code')}    绑定身份：{label or '(未填 binding_label)'}\n")
    try:
        token = client.poll_device(device["device_code"], interval=float(device.get("interval", 5)), timeout=float(device.get("expires_in", 600)))
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "stage": "poll", "error": f"{type(exc).__name__}: {exc}"}
    subject = f"ref:{ref}" if ref else (f"sub:{token.sub}" if token.sub else "default")
    if client.client_mode == "public":
        client.save(subject, token)
    return {
        "ok": True,
        "subject": subject,
        "mode": client.client_mode,
        "scope": token.scope,
        "refresh_token_saved": bool(token.refresh_token) and client.client_mode == "public",
        "token_store": str(s.divingfish_token_store) if client.client_mode == "public" else None,
    }


def _resolve_subject(raw: str) -> str:
    """把 `--subject default` 归一成本人主体（与读路径一致）。

    `me` 写入与 `b50`/`upload` 读取必须用**同一个** subject，否则读不到自己的快照。
    """
    val = (raw or "").strip()
    if val in ("", "default"):
        s = get_settings()
        return s.divingfish_subject_ref or val or "default"
    return val


def me_cmd(args, conn: sqlite3.Connection) -> dict:
    """读取某用户资料/成绩（需已绑定或已授权）。"""
    s = get_settings()
    if not s.divingfish_client_id:
        return {"ok": False, "error": "未配置 MIRUKU_DIVINGFISH_CLIENT_ID"}
    client = _client(s, conn=conn)
    subject = _resolve_subject(args.subject)
    try:
        profile = client.player_profile(subject)
    except NotBound as exc:
        return {"ok": False, "stage": "profile", "error": str(exc), "hint": "先跑 df_sync.py bind，或让用户在授权页同意"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "stage": "profile", "error": f"{type(exc).__name__}: {exc}"}
    # profile 可能带 bind_qq，输出前先脱敏（只留掩码字段）
    if isinstance(profile, dict):
        profile = {**profile}
        if profile.get("bind_qq"):
            profile["bind_qq"] = df.mask_qq(profile["bind_qq"])
    df.upsert_player(conn, profile.get("username", subject), profile)
    if args.records:
        data = client.player_records(subject)
        # 快照必须带 subject：读路径按主体过滤，避免多账号/群聊串号
        df.add_player_snapshot(conn, profile.get("username", subject), data, subject=subject)
        return {"ok": True, "profile": profile, "records": len(data.get("records") or []),
                "counts": df.counts(conn)}
    return {"ok": True, "profile": profile}


def b50_cmd(conn: sqlite3.Connection, subject: str = "") -> dict:
    """按**本人主体**取最新快照算 B50（纯本地，不联网）。

    不取「全库最新一条」，否则会把别人的成绩当成自己的。
    """
    from miruku.domain import df_rating

    subject = _resolve_subject(subject)
    row = df.latest_player_snapshot(conn, subject)
    if not row:
        return {"ok": False,
                "error": "没有本人成绩快照（或无法确认归属），先跑 df_sync.py me --records"}
    payload = json.loads(row["payload"] or "{}")
    music = {
        (int(r["song_id"]), r["type"]): {"is_new": bool(r["is_new"]), "version": r["version"], "title": r["title"]}
        for r in conn.execute("SELECT song_id, type, title, version, is_new FROM df_music")
    }
    out = df_rating.split_b50(payload.get("records") or [], music)
    out.update(ok=True, snapshot_rating=row["rating"], fetched_at=row["fetched_at"])
    return out


def _snapshot_dir() -> Path:
    path = ROOT / "data" / "secrets" / "write_snapshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def upload_cmd(args, conn: sqlite3.Connection) -> dict:
    """写成绩：预览 → 备份 → 写入 → 回读快照。默认关闭，必须显式 --confirm。"""
    s = get_settings()
    subject = _resolve_subject(args.subject)
    if not s.divingfish_enable_write:
        return {"ok": False, "stage": "guard", "error": "写入未启用：设置 MIRUKU_DIVINGFISH_ENABLE_WRITE=true 后再试"}
    if not subject:
        return {"ok": False, "stage": "guard", "error": "缺少 subject（设置 MIRUKU_DIVINGFISH_SUBJECT_REF 或传 --subject）"}
    if not s.divingfish_client_id:
        return {"ok": False, "stage": "guard", "error": "未配置 MIRUKU_DIVINGFISH_CLIENT_ID"}

    rows: list[dict] = []
    if args.file:
        raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
        rows = raw if isinstance(raw, list) else [raw]
    else:
        if not args.title:
            return {"ok": False, "stage": "args", "error": "需要 --title（或 --file）"}
        rows = [{
            "title": args.title,
            "type": (args.type or "").upper(),
            "level_index": int(args.level_index),
            "achievements": float(args.achievements),
            "fc": args.fc,
            "fs": args.fs,
        }]

    latest = df.latest_player_snapshot(conn, subject)
    old_records = (json.loads(latest["payload"]) if latest else {}).get("records") or []
    old_index = {(r.get("title"), r.get("type"), r.get("level_index")): r for r in old_records}
    preview = []
    for row in rows:
        key = (row.get("title"), str(row.get("type", "")).upper(), row.get("level_index"))
        old = old_index.get(key)
        preview.append({
            "row": row,
            "old_achievements": (old or {}).get("achievements"),
            "old_ra": (old or {}).get("ra"),
        })

    if not args.confirm:
        return {"ok": False, "stage": "preview", "preview": preview,
                "hint": "这是预览，未写入。确认无误后加 --confirm"}

    snap_dir = _snapshot_dir()
    stamp = __import__("datetime").datetime.now().strftime("%Y%m%d-%H%M%S")
    before = snap_dir / f"{stamp}-before.json"
    after = snap_dir / f"{stamp}-after.json"
    before.write_text(json.dumps({"subject": subject, "records": old_records}, ensure_ascii=False), encoding="utf-8")

    client = _client(s, conn=conn)
    result: dict = {"ok": False, "stage": "write"}
    try:
        if args.delete_all:
            if args.yes != "DELETE-ALL":
                return {"ok": False, "stage": "guard", "error": "删除全部成绩需 --yes DELETE-ALL"}
            result["response"] = client.delete_records(subject)
        else:
            result["response"] = client.update_records(subject, rows)
        data = client.player_records(subject)
        df.add_player_snapshot(conn, data.get("username", subject), data, subject=subject)
        after.write_text(json.dumps({"subject": subject, "records": data.get("records") or []}, ensure_ascii=False), encoding="utf-8")
        result.update(ok=True, stage="done", records=len(data.get("records") or []),
                      snapshot_before=str(before), snapshot_after=str(after))
    except Exception as exc:  # noqa: BLE001
        result.update(error=f"{type(exc).__name__}: {exc}", snapshot_before=str(before))
    return result


def doctor(*, probe: bool = False) -> dict:
    s = get_settings()
    out: dict = {
        "client_id": s.divingfish_client_id or "(未配置)",
        "client_secret": "已配置" if s.divingfish_client_secret else "未配置",
        "requested_mode": s.divingfish_client_mode,
        "scope_requested": s.divingfish_scope,
        "scope_count": len(s.divingfish_scope.split()),
        "scope_all": len(s.divingfish_scope.split()) == len(ALL_SCOPES),
        "token_store": str(s.divingfish_token_store),
        "token_store_exists": s.divingfish_token_store.exists(),
        "enable_write": s.divingfish_enable_write,
    }
    if not s.divingfish_client_id:
        out["verdict"] = "未配置 client_id：无法接入 OAuth，只能走 L0 公开数据 + 免认证 b50"
        return out
    client = OAuthClient(
        s.divingfish_client_id,
        s.divingfish_client_secret,
        mode=s.divingfish_client_mode,
        scope=s.divingfish_scope,
        token_store=s.divingfish_token_store,
    )
    out["resolved_mode"] = client.client_mode
    try:
        doc = client.discover(force=True)
        out["discovery"] = {
            "issuer": doc.get("issuer"),
            "token_endpoint": doc.get("token_endpoint"),
            "device_endpoint": doc.get("device_authorization_endpoint"),
            "scopes_supported": doc.get("scopes_supported"),
        }
        missing = [k for k in ALL_SCOPES if k not in (doc.get("scopes_supported") or [])]
        out["scope_not_offered_by_server"] = missing
    except Exception as exc:  # noqa: BLE001 - 自检要报错不要崩
        out["discovery_error"] = f"{type(exc).__name__}: {exc}"
        return out
    if probe:
        out["probe"] = client.probe_client_type()
    out["verdict"] = _verdict(out)
    return out


def _verdict(info: dict) -> str:
    mode = info.get("resolved_mode")
    probe = info.get("probe") or {}
    if mode == "confidential" and info.get("client_secret") == "未配置":
        return "阻塞：登记为机密客户端但没有 client_secret，所有换票都会 401 invalid_client；去控制台生成后写进 .env"
    if probe.get("inferred_mode") == "confidential_or_disabled":
        return (
            "阻塞：真机探测 401 invalid_client —— 不带 secret 的认证方式被拒，说明它不是公开客户端"
            "（机密客户端缺 client_secret，或应用被停用/信息未补全）。"
            "去 https://auth.diving-fish.com/console 确认部署形态并生成 client_secret；"
            "若控制台确实是「分发给用户各自部署」，那就是应用状态问题，检查是否被停用。"
        )
    if mode == "public":
        return "可用：公开客户端，走设备码绑定 + refresh token（无需 secret）；写入 scope 仍受人工审核限制"
    return "可用：机密客户端，走设备码绑定 + on-behalf-of 换票；写入 scope 仍受人工审核限制"


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="水鱼数据同步 / 自检 / 绑定")
    parser.add_argument("what", choices=["music", "stats", "ranking", "all", "check", "doctor", "bind", "me", "conflicts", "b50", "upload"])
    parser.add_argument("--db", default=str(ROOT / "data" / "miruku.db"))
    parser.add_argument("--force", action="store_true", help="忽略 ETag，强制重新拉取")
    parser.add_argument("--probe", action="store_true", help="doctor：向令牌端点发一次无害探测，反推客户端形态")
    parser.add_argument("--subject", default="default", help="me：换票用的 subject（ref:/sub:/qq:/username:）")
    parser.add_argument("--external-id", default="", help="bind：你自己的用户标识（QQ / 频道 ID / 自有 ID），用于算 ref 摘要")
    parser.add_argument("--label", default="", help="bind：同意页展示的遮挡身份串，如 'QQ 11****14'")
    parser.add_argument("--scope", default="", help="bind：本次申请的 scope（默认取配置全量）")
    parser.add_argument("--records", action="store_true", help="me：同时拉完整成绩并入 df_player_snapshot")
    parser.add_argument("--limit", type=int, default=50, help="conflicts：最多列出多少条")
    # upload：写成绩（默认只预览，必须 --confirm）
    parser.add_argument("--title", default="", help="upload：曲名（唯一凭证）")
    parser.add_argument("--type", default="", help="upload：SD / DX")
    parser.add_argument("--level-index", type=int, default=-1, help="upload：0-4")
    parser.add_argument("--achievements", type=float, default=0.0, help="upload：达成率，如 100.5")
    parser.add_argument("--fc", default="", help="upload：fc / fcp / 空字符串")
    parser.add_argument("--fs", default="", help="upload：sync / fs / fsp / 空字符串")
    parser.add_argument("--file", default="", help="upload：JSON 行数组（批量）")
    parser.add_argument("--confirm", action="store_true", help="upload：确认真正写入")
    parser.add_argument("--delete-all", action="store_true", help="upload：删除全部 maimai 成绩（危险）")
    parser.add_argument("--yes", default="", help="upload：删除需 --yes DELETE-ALL")
    args = parser.parse_args(argv)

    if args.what == "doctor":
        print(json.dumps(doctor(probe=args.probe), ensure_ascii=False, indent=2))
        return 0
    if args.what == "bind":
        print(json.dumps(bind_cmd(args), ensure_ascii=False, indent=2))
        return 0

    conn = connect(Path(args.db))
    try:
        if args.what == "music":
            result = sync_music(conn, force=args.force)
        elif args.what == "stats":
            result = sync_stats(conn, force=args.force)
        elif args.what == "ranking":
            result = sync_ranking(conn)
        elif args.what == "all":
            result = {
                "results": [sync_music(conn, force=args.force), sync_stats(conn, force=args.force), sync_ranking(conn)],
                "counts": df.counts(conn),
            }
        elif args.what == "me":
            result = me_cmd(args, conn)
        elif args.what == "conflicts":
            result = conflicts_cmd(conn, limit=args.limit)
        elif args.what == "b50":
            result = b50_cmd(conn, "" if args.subject in ("", "default") else args.subject)
        elif args.what == "upload":
            result = upload_cmd(args, conn)
        else:
            result = check(conn)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
