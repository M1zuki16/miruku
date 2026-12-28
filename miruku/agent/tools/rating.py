"""Rating、B50、理论上限与写成绩（`miruku.agent.tools` 包内实现）。

保证：所有数字都由 `miruku/domain/rating.py` 与 `domain/b50.py` 算，本模块只取数、组装；
算分顺序、评价系数、B15/B35 取枠的定义见 `docs/data.md §4.1`–§4.3，理论最高见 §4.5。
不负责：不重算公式、不加容差、缺定数时不猜——数据不够就返回 `available=false`。

理论上限不能写成 `50 × 最高单曲 Rating`：新曲枠池子浅时会明显高估（`docs/data.md §4.5`）。
"""

from __future__ import annotations

from typing import Any

from ...domain import b50 as b50_domain
from ...domain import rating as rating_domain
from ...store import repo
from . import ToolContext, _norm_server

#: 理论上限的数据基座：国服用 DXrating 国服定数（含国服覆盖）+ 国服版本窗口，
#: 日服 / 国际服 / 美服用 dxnet。不再使用 `data/official/ratings.yaml` 的固定 16668：
#: 单个来源没法核对，且换快照不会跟着变。现在每次从数据算，并标明服务器、来源与日期。
THEORETICAL_MAX_BASIS = {
    "cn": "DXrating（dxrating.net）国服定数（含国服覆盖）+ 国服版本",
    "jp": "DXrating（dxrating.net 官网数据）日服数据",
    "intl": "DXrating（dxrating.net 官网数据）国际服数据",
    "usa": "DXrating（dxrating.net 官网数据）美服数据",
}


def _df_current_label(conn) -> str:
    """水鱼侧的「当前版本」显示名：取新曲里出现次数最多的 version；没有数据时给「当前版本」。"""
    rows = conn.execute(
        "SELECT version, COUNT(*) AS n FROM df_music WHERE is_new = 1 AND version IS NOT NULL"
        " GROUP BY version ORDER BY n DESC LIMIT 1"
    ).fetchall()
    return str(rows[0]["version"]) if rows and rows[0]["version"] else "当前版本"


def _df_snapshot_date(conn) -> str:
    """水鱼成绩快照的日期（`df_music.fetched_at` 最大值，取前 10 位）；无数据给空串。"""
    row = conn.execute("SELECT MAX(fetched_at) AS ts FROM df_music").fetchone()
    return str(row["ts"])[:10] if row and row["ts"] else ""


def _theoretical_max_cn(ctx: ToolContext) -> dict[str, Any]:
    """国服理论上限：DXrating 国服定数 + 国服版本窗口。

    - B15 池：国服当前版本 + 前 N 个版本（默认 1，与 DXrating 一致，`docs/data.md §4.3.1`）；
    - B35 池：其余国服可玩谱面；
    - 定数：先取 `sheet_server_override` 的国服覆盖，缺失才用 dxdata 基线；
    - 宴谱与非 SD/DX 谱面排除（`is_special=0` 且 type 过滤），它们不计 Rating。

    国服版本数据缺失时返回 `available=false`，由调用方决定降级到 dxnet 并标明来源。
    """
    from ...config import get_settings

    versions = [v for v, _ in repo.cn_versions(ctx.conn)]
    if not versions:
        return {"available": False}
    current_cn = versions[0]
    previous = versions[1:1 + max(0, int(ctx.b15_include_previous))]
    allowed = {current_cn, *previous}
    # level-contract: fallback — 国服定数覆盖优先，缺失回落 dxdata 基线（理论最高口径）
    rows = ctx.conn.execute(
        "SELECT cs.cn_version, COALESCE(o.internal_level, sh.jp_baseline_level) AS lv"
        " FROM cn_songs cs"
        " JOIN sheets sh ON sh.song_id = cs.song_id"
        " LEFT JOIN sheet_server_override o ON o.sheet_id = sh.id AND o.server = 'cn'"
        " WHERE sh.is_special = 0 AND lower(sh.type) IN ('std','dx')"
    ).fetchall()
    b15: list[int] = []
    b35: list[int] = []
    for r in rows:
        lv = r["lv"]
        if lv is None or float(lv) <= 0:
            continue
        bucket = b15 if r["cn_version"] in allowed else b35
        bucket.append(rating_domain.single_rating(float(lv), 1.005, is_ap=ctx.ap_bonus).total)
    if not b15 and not b35:
        return {"available": False}
    b15.sort(reverse=True)
    b35.sort(reverse=True)
    return {
        "available": True,
        "max_rating": sum(b15[:b50_domain.B15_SIZE]) + sum(b35[:b50_domain.B35_SIZE]),
        "b15_sum": sum(b15[:b50_domain.B15_SIZE]),
        "b35_sum": sum(b35[:b50_domain.B35_SIZE]),
        "b15_pool": len(b15),
        "b35_pool": len(b35),
        "current_version": current_cn,
        "b15_versions": sorted(allowed),
        "data_date": get_settings().data_snapshot,
        "basis": THEORETICAL_MAX_BASIS["cn"],
    }


def _theoretical_max_dxnet(ctx: ToolContext, server: str) -> dict[str, Any]:
    """日服 / 国际服 / 美服理论上限：完全按 dxrating.net 官网数据算。

    - 谱面池：`jp_baseline_level`（`is_special=0` 排除宴谱）；
    - 当前版本：`versions.release_date` 最大者，不硬编码版本名；
    - 国际服 / 美服只有等级标签、没有配套定数（`sheet_server_override` 对这两服基本为空），
      所以定数仍取 dxdata 基线，返回里用 `level_basis` 说明，避免被读成「该服实测定数」。
    """
    current = repo.current_version(ctx.conn)
    prev = b50_domain.previous_versions(repo.versions(ctx.conn), current, ctx.b15_include_previous)
    allowed = b50_domain.b15_version_set(current, prev)
    # level-contract: fallback — 理论最高按 KB 基线（日服口径）算，与改造前同一口径
    rows = ctx.conn.execute(
        "SELECT jp_baseline_level, version FROM sheets WHERE is_special = 0"
    ).fetchall()
    # level-contract: fallback — 全库最大值，单张谱面差异不影响上限；一致性测试守住「解析后最大 == KB 最大」
    pairs = [(float(r["jp_baseline_level"]), r["version"]) for r in rows]
    b15: list[int] = []
    b35: list[int] = []
    for level, version in pairs:
        bucket = b15 if version in allowed else b35
        bucket.append(rating_domain.single_rating(level, 1.005, is_ap=ctx.ap_bonus).total)
    b15.sort(reverse=True)
    b35.sort(reverse=True)
    from ...config import get_settings

    return {
        "available": True,
        "max_rating": sum(b15[:b50_domain.B15_SIZE]) + sum(b35[:b50_domain.B35_SIZE]),
        "b15_sum": sum(b15[:b50_domain.B15_SIZE]),
        "b35_sum": sum(b35[:b50_domain.B35_SIZE]),
        "b15_pool": len(b15),
        "b35_pool": len(b35),
        "current_version": current,
        "b15_versions": sorted(allowed),
        "data_date": get_settings().data_snapshot,
        "basis": THEORETICAL_MAX_BASIS.get(server, THEORETICAL_MAX_BASIS["jp"]),
        "level_basis": "dxdata 基线定数" if server in ("intl", "usa") else "dxdata 定数",
    }


def theoretical_max_for_server(ctx: ToolContext, server: str | None = None) -> dict[str, Any]:
    """分服理论上限的统一入口：`cn` 走国服定数 + 国服版本，其余服走 dxnet。

    `all` 没有「全服上限」这个概念，按 `cn` 处理。
    """
    srv = _norm_server(server or ctx.region_server or "cn")
    if srv == "all":
        srv = "cn"
    out: dict[str, Any] = {}
    if srv == "cn":
        out = _theoretical_max_cn(ctx)
        if not out.get("available"):
            # 国服版本数据缺失时如实回退 dxnet，并标明（不编数值）
            out = _theoretical_max_dxnet(ctx, srv)
            out["basis"] = "DXrating（国服版本数据缺失，暂按官网基线）"
            out["fallback"] = "cn_songs_empty"
    else:
        out = _theoretical_max_dxnet(ctx, srv)
    out.update(server=srv, ap_included=ctx.ap_bonus, source="data-derived")
    out["b15_policy"] = {
        "include_previous_versions": ctx.b15_include_previous,
        "b15_versions": out.get("b15_versions") or [out.get("current_version")],
        "policy": "current-only" if not ctx.b15_include_previous else f"current+{ctx.b15_include_previous}",
    }
    return out


def theoretical_max_diagnostics(ctx: ToolContext) -> dict[str, Any]:
    """理论上限的内部诊断：三服并列 + 各自基座。只给 CLI 与运维看，不进模型上下文。"""
    servers = {}
    for srv in ("cn", "jp", "intl"):
        d = theoretical_max_for_server(ctx, srv)
        servers[srv] = {
            "max_rating": d.get("max_rating"),
            "b15_sum": d.get("b15_sum"),
            "b35_sum": d.get("b35_sum"),
            "b15_pool": d.get("b15_pool"),
            "b35_pool": d.get("b35_pool"),
            "current_version": d.get("current_version"),
            "data_date": d.get("data_date"),
            "basis": d.get("basis"),
        }
    return {"servers": servers, "current": servers.get("cn"), "ap_included": ctx.ap_bonus}


def _theoretical_max(ctx: ToolContext, server: str | None = None) -> dict[str, Any]:
    """模型可见的理论上限：只给结论与来源，不给内部推算过程。

    - 国服按 DXrating 国服定数 + 国服版本，日服 / 国际服 / 美服按 dxnet；
    - 不回「本地快照值 / 官方值 / 差多少分」这类内部对照，模型照着念只会念错；
    - 返回必须能让回答写清「哪个服、哪套数据、哪一天」，否则这个数字无法核对。
    """
    d = theoretical_max_for_server(ctx, server)
    if not d.get("available", True):
        return {"available": False, "server": d.get("server"),
                "note": "这个服暂时没有可用的定数数据，无法给出理论上限；不要编造。"}
    return {
        "available": True,
        "max_rating": d["max_rating"],
        "server": d["server"],
        "data_source": d["basis"],
        "current_version": d["current_version"],
        "data_date": d["data_date"],
        "ap_included": d["ap_included"],
        "b15_policy": d["b15_policy"],
        "note": "数值由该服定数全量算出（已排除宴谱）；回答要写明服务器 + 数据来源 + 日期。"
                "国服数据来源是 DXrating 国服定数（含国服覆盖），不是水鱼，不要写成「水鱼」。"
                "B15 池的版本以本返回的 b15_policy 为准（国服取 cn_songs 当前+上一版本，"
                "日服/国际服取 dxnet 当前+上一版本）；可能与「运行时事实」里的数据版本不同。"
                "禁止用 50×最高单曲 估算，也不要解释内部推算过程。",
    }


def _calc_single_rating(ctx: ToolContext, internal_level: float, achievement_percent: float, is_ap: bool = False) -> dict[str, Any]:
    """算单曲 Rating（`docs/data.md §4.1`：先乘、再 floor、最后加 AP 的 1）。

    AP 需要 100% 以上；模型在 98% 场景误传 AP 时按非 AP 计，并把 `ap_requested` 与
    `ap_bonus` 一起回传，回答可以据此说明「这次没算 AP 加成」。
    """
    # AP 加成只在 100% 以上成立，且受 MIRUKU_RATING_AP_BONUS 开关控制。
    # 判断走 domain 的 `ap_applies`：这 1 分改的是最终分数，门槛不能留在工具层
    # （`docs/conventions.md §4.1`）。工具只负责把「请求了但没生效」如实回传。
    effective_ap = bool(is_ap) and rating_domain.ap_applies(
        rating_domain.achievement_from_percent(float(achievement_percent)), ctx.ap_bonus
    )
    r = rating_domain.single_rating_percent(float(internal_level), float(achievement_percent), is_ap=effective_ap)
    return {
        "internal_level": r.internal_level,
        "achievement_percent": achievement_percent,
        "grade": r.grade,
        "coefficient": r.coefficient,
        "effective_rate": r.effective_rate,
        "base": r.base,
        "ap_bonus": r.ap_bonus,
        "ap_bonus_enabled": ctx.ap_bonus,
        "ap_requested": is_ap,
        "rating": r.total,
        "formula": r.formula(),
    }


def _required_achievement(ctx: ToolContext, internal_level: float, target_rating: int, is_ap: bool = False) -> dict[str, Any]:
    """反推达成率（`docs/data.md §4.2`）：返回首个能达到或超过目标分的档位。

    系数跳变导致部分目标分拿不到，所以结果可能略高于目标；这是可算出来的结果，
    不是取整误差，回答里也不该用「大约」修饰。

    `percent` 是档位**下界**，按它打到的实际分数可能高于目标——所以这里把实际分数
    `rating_at_percent` 一起返回：不返回的话模型只能自己乘，实测会说出「刚好 300」
    （14.0 定数按 100.0% 实际是 302）。同理，达不到目标时把封顶分数直接给出来。
    """
    lv = float(internal_level)
    req = rating_domain.required_achievement(lv, int(target_rating), is_ap=is_ap)
    if req is None:
        cap_no_ap = rating_domain.single_rating(lv, float(rating_domain.RATE_CAP))
        cap_with_ap = rating_domain.single_rating(lv, float(rating_domain.RATE_CAP), is_ap=True)
        return {
            "possible": False,
            "max_rating": cap_no_ap.total,
            "max_rating_with_ap": cap_with_ap.total,
            "formula": cap_no_ap.formula(),
            "note": (
                "该定数即使 101.0%（AP 加成）也拿不到目标分。"
                "回答必须给出：封顶分数（`max_rating_with_ap` 带 AP、`max_rating` 不带）、"
                "达成率 101.0% 对应的**评级档位**（如 SSS），以及达成目标分需要 AP 这一条件；"
                "`formula` 是可核对的算式，照抄即可，不要自己再写一个；"
                "不要用「大概 / 大约 / 约」修饰任何数字，直接给工具返回的精确值。"
            ),
        }
    achieved_res = rating_domain.single_rating(lv, float(req.rate), is_ap=is_ap)
    # 公式一并给出（与 `calc_single_rating` 同一个 `RatingResult.formula()`）：
    # 不给的话模型会自己编一个 —— 实测出现过「单曲 Rating = 定数 × 达成率系数 × 100」这种式子。
    return {
        "possible": True,
        "grade": req.grade,
        "rate": float(req.rate),
        "percent": req.percent,
        "rating_at_percent": achieved_res.total,
        "formula": achieved_res.formula(),
        "note": (
            "系数跳变可能使结果略高于目标分。"
            "返回里的 grade 就是该达成率对应的**评级档位**（如 SSS / SS+ / S）："
            "回答必须把 grade 和 percent（达成率）一起写出来，不能只报百分比或只报分数；"
            "`rating_at_percent` 是这个达成率下的实际单曲 Rating，可能高于目标分——"
            "要报实际分数，不要说「刚好拿到目标分」。"
            "`formula` 是可核对的算式，照抄即可，不要自己再写一个。"
            "不要用「大概 / 大约 / 约」修饰任何数字，直接给工具返回的精确值。"
        ),
    }


def _b50_summary(ctx: ToolContext) -> dict[str, Any]:
    """本人 B50：按请求者主体读最新成绩快照，按 is_new 拆 B15/B35。

    边界（都是为了不把别人的成绩当成本人的）：
    - 只按 `ctx.subject_ref` 取快照；取不到就 `available=false`，绝不回退成「全库最新一条」；
    - 返回里不含 username / QQ 等身份字段，回答层不需要，也不该展示；
    - 只服务「我的成绩」；查他人成绩由回答层直接拒绝，不调用本工具。
    """
    # 局部导入：水鱼相关的 domain / store 模块只在真被调用时才加载
    import json

    from ...domain import df_rating as df_rating_domain
    from ...store import divingfish as df_store

    subject = ctx.subject_ref
    row = df_store.latest_player_snapshot(ctx.conn, subject)
    if not row:
        return {
            "available": False,
            "note": "尚未同步本人成绩，或无法确认这份快照属于当前绑定账号："
                    "先跑 scripts/df_sync.py me --records；不得编造任何成绩或 B50",
        }
    payload = json.loads(row["payload"] or "{}")
    music = {
        (int(r["song_id"]), r["type"]): {"is_new": bool(r["is_new"]), "version": r["version"], "title": r["title"]}
        for r in ctx.conn.execute("SELECT song_id, type, title, version, is_new FROM df_music")
    }
    out = df_rating_domain.split_b50(payload.get("records") or [], music)
    out.update(
        available=True,
        snapshot_rating=row["rating"],
        fetched_at=row["fetched_at"],
        note="这是「本人」的水鱼成绩快照；不要展示账号名/QQ。他人成绩一律拒绝查询。",
    )
    return out


def _update_score(
    ctx: ToolContext,
    title: str,
    type: str,
    level_index: int,
    achievements: float,
    fc: str = "",
    fs: str = "",
    confirm: bool = False,
) -> dict[str, Any]:
    """代用户改 / 上传成绩：默认只预览，`confirm=true` 才写。

    写入一旦发出就不重试：本实现不带幂等键，重试无法判断上一次是否已生效，可能写两遍。
    回读失败也不谎报「没写」——返回 `written_unverified` 并落一份 after 快照，让人去核对。
    前置条件是三件都齐：`enable_write` 开关、绑定 subject、`MIRUKU_DIVINGFISH_CLIENT_ID`。
    """
    import json
    from datetime import datetime
    from pathlib import Path

    from ...config import ROOT, get_settings
    from ...store import divingfish as df_store

    s = get_settings()
    if not ctx.enable_write:
        return {"ok": False, "blocked": True,
                "error": "写入未启用（MIRUKU_DIVINGFISH_ENABLE_WRITE=false）"}
    subject = ctx.subject_ref or s.divingfish_subject_ref
    if not subject:
        return {"ok": False, "error": "缺少绑定 subject（先跑 df_sync.py bind / me）"}
    if not s.divingfish_client_id:
        return {"ok": False, "error": "缺少 MIRUKU_DIVINGFISH_CLIENT_ID"}

    row = {
        "title": title,
        "type": str(type or "").upper(),
        "level_index": int(level_index),
        "achievements": float(achievements),
        "fc": fc or "",
        "fs": fs or "",
    }
    # 预览与写入都只读本人主体的快照；没有旧快照就当作此前没有这条成绩
    latest = df_store.latest_player_snapshot(ctx.conn, subject)
    old_records = (json.loads(latest["payload"]) if latest else {}).get("records") or []
    old = next(
        (r for r in old_records
         if r.get("title") == row["title"] and r.get("type") == row["type"]
         and r.get("level_index") == row["level_index"]),
        None,
    )
    preview = {
        "row": row,
        "old_achievements": (old or {}).get("achievements"),
        "old_ra": (old or {}).get("ra"),
    }
    if not confirm:
        return {"ok": False, "stage": "confirm_required", "preview": preview,
                "hint": "先把 old→new 给用户看并等明确确认；用户确认后再以 confirm=true 调用一次"}

    # 局部导入：写入路径只在 confirm=true 时才需要 OAuth 客户端
    from ...adapters.divingfish_oauth import OAuthClient

    snap_dir = Path(ROOT) / "data" / "secrets" / "write_snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    before = snap_dir / f"{stamp}-before.json"
    after = snap_dir / f"{stamp}-after.json"
    before.write_text(json.dumps({"subject": subject, "records": old_records}, ensure_ascii=False), encoding="utf-8")

    client = OAuthClient(s.divingfish_client_id, s.divingfish_client_secret,
                         mode=s.divingfish_client_mode, scope=s.divingfish_scope,
                         token_store=s.divingfish_token_store,
                         quota_hook=lambda p: df_store.log_quota(ctx.conn, p))
    # 写入与回读分开 try：写入已提交时，回读失败不能报成「没写」
    try:
        resp = client.update_records(subject, [row])
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "stage": "write_failed", "error": f"{type(exc).__name__}: {exc}",
                "snapshot_before": str(before)}
    try:
        data = client.player_records(subject)
    except Exception as exc:  # noqa: BLE001
        after.write_text(
            json.dumps({"subject": subject, "reconcile": "read_back_failed",
                        "write_response": resp, "rows": [row]}, ensure_ascii=False),
            encoding="utf-8",
        )
        return {"ok": True, "stage": "written_unverified", "response": resp,
                "verify_error": f"{type(exc).__name__}", "records": None,
                "snapshot_before": str(before), "snapshot_after": str(after),
                "note": "写入已提交但回读失败：不要重复写入，先跑 df_sync.py me --records 核对"}
    try:
        df_store.add_player_snapshot(ctx.conn, data.get("username", subject), data, subject=subject)
        after.write_text(json.dumps({"subject": subject, "records": data.get("records") or []}, ensure_ascii=False),
                         encoding="utf-8")
        return {"ok": True, "stage": "written", "response": resp, "records": len(data.get("records") or []),
                "snapshot_before": str(before), "snapshot_after": str(after)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "stage": "written_unsnapshotted", "response": resp,
                "snapshot_error": f"{type(exc).__name__}", "snapshot_before": str(before)}
