"""推分目录（`miruku.agent.tools` 包内实现）。

保证：分档、排序、可打上限全部来自 `miruku/domain/practice.py`；档位定义与排序规则见
`docs/data.md §4.4`，本模块只负责取候选、按标签补位、记会话账本。
不负责：不判「该不该练」、不改档位边界、不替用户决定练习重点。

`note` 与 `plan_text` 是给模型的行为约束（原样呈现、不得改顺序）。`plan_text` 里的档位名
被 `tests/unit/test_kb_and_tools.py::test_tool_practice_plan` 直接断言，改措辞要先看这条测试。
"""

from __future__ import annotations

from typing import Any

from ...domain import practice as practice_domain
from ...store import df_merge, repo
from . import ToolContext, _norm_server

#: 候选池在标称定数上往下放宽多少：拟合定数最多比标称低 0.9，粗筛要多留一档
POOL_MARGIN_BELOW = 1.0


def _practice_pool(
    ctx: ToolContext,
    low: float,
    high: float,
    tag_clause: str,
    tag_params: tuple[str, ...],
    server: str | None = None,
) -> tuple[list[Any], bool]:
    """取候选池（标称定数区间 `[low-POOL_MARGIN_BELOW, 15.0]`），返回 `(rows, 是否退回无标签)`。

    这里只做粗筛，真正的分档在 `practice_domain.classify_tier` 里按「全服达成率，缺失则拟合定数」
    判。窗口必须放宽：标称 14.7 而拟合 13.8 的谱面正是要推给玩家的那一类，在 SQL 层按标称筛掉
    就再也见不到它了。
    """
    srv = (server or ctx.region_server or "cn").lower()
    server_sql = "" if srv == "all" else "AND (';' || sh.server_ids || ';') LIKE ? "
    server_params: tuple[Any, ...] = () if srv == "all" else (f"%;{srv};%",)
    # level-contract: fallback — 粗筛只用标称定数；分档与排序按达成率 + 拟合定数在内存里做
    head = (
        "SELECT s.title, sh.type, sh.difficulty, sh.level, sh.jp_baseline_level AS internal_level,"
        " sh.server_ids, sh.id "
        "FROM sheets sh JOIN songs s ON s.id = sh.song_id "
        "WHERE sh.is_special = 0 AND sh.difficulty IN ('expert','master','remaster') "
    )
    lo = max(1.0, low - POOL_MARGIN_BELOW)
    # level-contract: fallback — 上界直接给全库上限；能不能打由拟合定数在内存里判
    # level-contract: fallback — 区间按 KB 基线取，随后逐张用 df_merge 复核（见 _to_candidates）
    sql = head + "AND sh.jp_baseline_level BETWEEN ? AND ? " + server_sql + tag_clause + "ORDER BY s.title"
    rows = ctx.conn.execute(sql, (lo, 15.0, *server_params, *tuple(tag_params))).fetchall()
    if tag_params and not rows:
        rows = ctx.conn.execute(sql.replace(tag_clause, ""), (lo, 15.0, *server_params)).fetchall()
        return rows, True
    return rows, False


def _tier_header(tier: practice_domain.Tier) -> str:
    """档位小标题只给档名（`稳分区` / `主练区` / `挑战区`）。

    原来每档还带一句「全服均 ≥100%，SSS 以上是常态」。首轮 `plan_text` 的分档行已经说过，
    每档再说一遍既占字数，又会诱发模型把这句解释复述一遍（实测多出 40 字）。
    """
    return tier.name


def _candidate_text(c: practice_domain.Candidate) -> str:
    """候选的一行说明：`曲名（难度 标称｜拟合｜全服均）`。

    原来每首写全「标称 13.6 / 拟合 13.20，低 0.4 / 全服均 100.37%」，9 首就 400 多字，
    追问时整段复读。现在标签压短，数字一个不少（`fit_delta` 这类派生值仍在结构化字段里）；
    MASTER 占绝大多数，所以省略难度二字，只有 Re:MASTER / EXPERT 才标出来。
    """
    diff = "" if c.difficulty == "MASTER" else f"{c.difficulty} "
    head = f"{c.title}（{diff}{c.internal_level:.1f}"
    if c.fit_level is not None:
        head += f"｜拟合 {c.fit_level:.2f}"
    if c.avg_achievement is not None:
        head += f"｜均 {c.avg_achievement:.2f}%"
    return head + "）"


def _practice_catalog(
    ctx: ToolContext,
    current_rating: int,
    target_rating: int | None = None,
    user_level: float | None = None,
    focus: str | None = None,
    server: str | None = None,
    level_cap: float | None = None,
    exclude_titles: list[str] | None = None,
    fresh: bool = False,
) -> dict[str, Any]:
    """推分目录：按当前 / 目标 Rating 给三档候选，附 98% 对照。

    推荐条件两条（定义在 `practice_domain`）：标称 ≥ SSS+ 达标所需，拟合 ≤ 可打上限。
    分档依据是全服达成率（水鱼 `chart_stats.avg`，见 `docs/data.md §4.4`）：≥100% 稳分区、
    99–100% 主练区、<99% 挑战区。定数再高，只要全服普遍只打到 S/S+，也不进稳分区。
    档内排序按达成率降序，再按「拟合 − 标称」升序。没有 avg（干净检出 / CI）时按拟合定数分档。

    `level_cap` 不再由模型按分数段自填——同一分数段两个人能填出不同结果；默认由代码按当前分算，
    只有用户明确说「我能打 N 级」时才传 `user_level=N`。

    `level_cap` 入参只为旧调用方保留：传了也忽略。schema 曾暴露它而实现不收，模型照 schema
    调用就是 TypeError。

    多轮追加：`ctx.practice_ledger` 记本会话推过的曲名。带账本调用时跳过已推过的、从候选池继续
    往下取，`batch` / `skipped_seen` / `tier_remaining` 反映进度。`exclude_titles` 是用户点名
    不要的曲目，`fresh=True` 清空账本从第一批重来。
    """
    ignored_level_cap = level_cap is not None
    policy_cap = practice_domain.level_cap_for_rating(int(current_rating))
    if user_level is not None:
        try:
            cap = practice_domain.level_cap_from_level(float(user_level))
        except (TypeError, ValueError):
            cap = policy_cap
            user_level = None
    else:
        cap = policy_cap

    plan = practice_domain.build_practice_plan(
        int(current_rating), target_rating, cap, focus
    )

    srv = _norm_server(server or ctx.region_server or "cn")

    # 多轮追加推荐：会话账本 + 用户显式排除。
    # 没有账本（单轮 CLI / 评测 / 直接调 handler）时 blocked 恒为空，输出与旧版逐字一致。
    ledger = ctx.practice_ledger
    if ledger is not None:
        if fresh:
            ledger.reset()
        # 账本按服隔离：它记的是「这个服候选池的进度」。混着用会让切服后 skipped_seen 虚高，
        # 甚至一次就报「推完了」——国服推过的曲名不该算进日服的账。
        ledger.use_region(srv)
    seen_before = ledger.seen() if ledger is not None else set()
    explicit_titles = [str(t).strip() for t in (exclude_titles or ()) if str(t or "").strip()]
    blocked: set[str] = set(seen_before)
    blocked.update(practice_domain.normalize_title(t) for t in explicit_titles)
    batch = ledger.batches + 1 if ledger is not None else 1

    # 标签过滤：focus 是模型传参，先映射成库里的 tag_id；不认识的不加过滤，免得编造标签
    tag_rows = ctx.conn.execute("SELECT id, name FROM tags").fetchall()
    name_to_id = {r["name"]: str(r["id"]) for r in tag_rows if r["name"]}
    tag_ids = [name_to_id[t] for t in plan.tags if t in name_to_id]
    focus_used = [t for t in plan.tags if t in name_to_id]
    tag_clause = ""
    tag_params: tuple[str, ...] = ()
    if tag_ids:
        placeholders = ",".join("?" * len(tag_ids))
        tag_clause = (
            "AND EXISTS (SELECT 1 FROM tag_sheets ts WHERE ts.sheet_id = sh.id "
            f"AND ts.tag_id IN ({placeholders})) "
        )
        tag_params = tuple(tag_ids)

    srv = _norm_server(server or ctx.region_server or "cn")
    pool_rows, used_fallback = _practice_pool(
        ctx, plan.low, plan.high, tag_clause, tag_params, server=srv
    )
    # 标签过滤后常凑不满（低分段尤其明显）：另备一份不带标签的池，按档补位
    all_rows: list[Any] = []
    if tag_params:
        all_rows, _ = _practice_pool(ctx, plan.low, plan.high, "", (), server=srv)

    def _to_candidates(rows: list[Any]) -> list[practice_domain.Candidate]:
        out: list[practice_domain.Candidate] = []
        for r in rows:
            res = df_merge.resolved_level_of(ctx.conn, r["id"], srv)
            # level-contract: fallback — 解析不到（索引缺行）才用行内裸值
            level = res.internal_level if (res is not None and res.internal_level is not None) else r["internal_level"]
            text = res.level_text if (res is not None and res.level_text) else r["level"]
            fit = df_merge.fitted_level(ctx.conn, r["id"])
            avg = df_merge.chart_avg(ctx.conn, r["id"])
            out.append(
                practice_domain.Candidate(
                    title=r["title"],
                    type=r["type"].upper(),
                    difficulty=repo.DIFFICULTY_CN.get(r["difficulty"], r["difficulty"]),
                    level_text=text,
                    internal_level=float(level),
                    fit_level=(round(fit[0], 2) if fit else None),
                    fit_count=(fit[1] if fit else None),
                    avg_achievement=(round(avg, 2) if avg is not None else None),
                    servers=";".join(s for s in (r["server_ids"] or "").split(";") if s) or "-",
                    level_source=(res.source if res is not None else ""),
                )
            )
        return out

    def _recommendable(c: practice_domain.Candidate) -> bool:
        """两条硬条件，缺一不可。

        1. 标称定数 ≥ 可推荐下限：可行时下限是 SSS+ 达标所需，再低连最好评级都到不了平均线，
           推它白练；目标不可行时下限取上限 −0.6——目标够不到也要按上限附近练，不能干脆不推。
        2. 拟合定数 ≤ 可打上限：实际难度超过上限，打了也出不了分。没有拟合数据时用标称代替。
        """
        if c.internal_level < plan.low - 1e-9:
            return False
        hardness = c.fit_level if c.fit_level is not None else c.internal_level
        return hardness <= plan.high + 1e-9

    pool = [c for c in _to_candidates(pool_rows) if _recommendable(c)]
    pool_all = [c for c in _to_candidates(all_rows) if _recommendable(c)] if tag_params else []

    # 全库已有达成率时只推有数据的谱面：把「无 avg」的塞进「稳分区（≥100%）」自相矛盾。
    # 整库都没有 avg（干净检出）时才退回按拟合定数分档。
    has_avg = any(c.avg_achievement is not None for c in pool)
    if has_avg:
        pool = [c for c in pool if c.avg_achievement is not None]
        pool_all = [c for c in pool_all if c.avg_achievement is not None]

    # 档位计数用不带标签过滤的全库池：这样该档凑不满时，能分清「库里没有这类谱面」
    # 与「这一类在本会话已经推完」——两者的回答措辞完全不同。
    universe = pool_all if pool_all else pool

    def _is_blocked(c: practice_domain.Candidate) -> bool:
        return practice_domain.normalize_title(c.title) in blocked

    songs: dict[str, list[dict[str, Any]]] = {}
    extra_lines: list[str] = []
    fallback_bands: list[str] = []
    if used_fallback:
        fallback_bands.append("全部档位")
    seen_titles: set[str] = set()        # 本次回答内跨档去重，存原始曲名（输出要用）
    picked_this_call: list[str] = []
    tier_remaining: dict[str, int] = {}
    tiers_exhausted: list[str] = []
    any_avg = has_avg
    for tier in plan.tiers:
        tier_all = practice_domain.tier_candidates(
            universe, tier.name, plan.need_sssp, plan.need_sss
        )
        tier_pool = [
            c
            for c in practice_domain.tier_candidates(
                pool, tier.name, plan.need_sssp, plan.need_sss
            )
            if not _is_blocked(c)
        ]
        picked = practice_domain.rank_tier(
            tier_pool, tier.name, plan.need_sssp, plan.need_sss, limit=3
        )
        if len(picked) < 3 and pool_all:
            # 标签过滤后该档不足 3 首，用全部谱面补位；合并后重新排序，
            # 保证输出仍符合「达成率降序 → 拟合−标称 升序」。
            relaxed = [
                c
                for c in pool_all
                if not _is_blocked(c) and c.title not in {x.title for x, _ in picked}
            ]
            extra = practice_domain.rank_tier(
                relaxed, tier.name, plan.need_sssp, plan.need_sss, limit=3
            )
            if extra:
                picked = practice_domain.rank_tier(
                    [c for c, _ in picked] + [c for c, _ in extra],
                    tier.name, plan.need_sssp, plan.need_sss, limit=3,
                )
                fallback_bands.append(tier.name)
        for c, _basis in picked:
            if c.avg_achievement is not None:
                any_avg = True
            seen_titles.add(c.title)
            blocked.add(practice_domain.normalize_title(c.title))
            picked_this_call.append(c.title)
        # 下一批在该档还能推几首：已扣掉本批与历史批次，用来回答「还剩多少」
        tier_remaining[tier.name] = sum(1 for c in tier_all if not _is_blocked(c))
        exhausted = bool(tier_all) and not picked
        if exhausted:
            tiers_exhausted.append(tier.name)
        songs[tier.name] = [
            {
                "title": c.title,
                "type": c.type,
                "difficulty": c.difficulty,
                "level": c.level_text,
                "internal_level": c.internal_level,
                "fit_level": c.fit_level,
                "fit_count": c.fit_count,
                "fit_delta": c.fit_delta,
                "avg_achievement": c.avg_achievement,
                "basis": basis,
                "servers": c.servers,
                "level_source": c.level_source,
            }
            for c, basis in picked
        ]
        header = _tier_header(tier)
        if picked:
            extra_lines.append(header + "：" + "；".join(_candidate_text(c) for c, _ in picked))
        elif exhausted:
            extra_lines.append(
                header + f"：本会话该档已推荐完（共 {len(tier_all)} 首），"
                "换个练习重点或说「重新推荐」再开一批。"
            )
        else:
            extra_lines.append(header + "：库里暂无匹配的谱面（该档暂不点名曲目）。")

    # ---- plan_text：只放这一轮该显示的那一段 ----
    # 原来把 `build_practice_plan` 的整段说明（按 B50 折算、各评级所需定数、推荐条件、分档依据、
    # 定数对照）整段拼进来，追问第 2、3 批仍原样复读 8 行，用户看到的是一堵墙，只有末尾变了。
    # 现在：首轮 = 目标 + 一句分档/筛选说明 + 本批候选；追问批次 = 目标 + 本批进度 + 本批候选。
    # 细项仍留在结构化字段里，用户追问时模型可以展开，不必每轮复读。
    plan_text = (
        f"当前 Rating {plan.current_rating} → 目标 {plan.target_rating}"
        f"（需 +{plan.delta}）。"
    )
    # 国服是默认口径，标题不必每轮写「仅列 cn 已收录」；换服时才提示
    suffix = "" if srv == "cn" else f"（仅列 {srv} 已收录）"
    if batch <= 1:
        plan_text += (
            "\n分档：全服达成率 ≥100% 稳 / 99–100% 主练 / ＜99% 挑战；"
            f"已按「标称 ≥ {plan.need_sssp:.1f}、拟合 ≤ {plan.high:.1f}」筛过。"
        )
        if focus_used:
            plan_text += f"\n练习重点：{'、'.join(focus_used)}。"
    else:
        # 追问批次不复读「当前 Rating / 按 B50 折算 / 各评级 / 定数对照」：上一轮刚看过
        plan_text = f"目标 {plan.target_rating} · 第 {batch} 批（已跳过此前推荐过的 {len(seen_before)} 首）："
    if srv not in ("cn", "all"):
        plan_text += "\n注：拟合定数与全服达成率来自水鱼国服样本，非该服数据，仅作难度参考。"
    if explicit_titles:
        shown = "、".join(f"《{t}》" for t in explicit_titles[:5])
        more = " 等" if len(explicit_titles) > 5 else ""
        plan_text += f"\n按你的要求跳过：{shown}{more}。"
    plan_text += f"\n候选曲目{suffix}：\n" + "\n".join(extra_lines)
    if ledger is not None and not picked_this_call:
        plan_text += (
            f"\n本会话的候选曲目已全部推荐完（共 {len(seen_before)} 首）："
            "换个练习重点或目标，或说「重新推荐」从头再来。"
        )

    if ledger is not None and picked_this_call:
        ledger.remember(picked_this_call)

    return {
        "current_rating": plan.current_rating,
        "target_rating": plan.target_rating,
        "delta": plan.delta,
        "level_cap": plan.level_cap,
        "level_cap_source": "user" if user_level is not None else "policy",
        "level_cap_ignored": ignored_level_cap,
        "feasible": plan.feasible,
        "playable_range": {"low": plan.low, "high": plan.high},
        "need_sssp": plan.need_sssp,
        "need_sss": plan.need_sss,
        "tiers": [
            {"name": t.name, "avg_low": t.avg_low, "avg_high": t.avg_high, "label": t.label}
            for t in plan.tiers
        ],
        "tags": list(plan.tags),
        "query": plan.query,
        "table": [{"level": lv, "expected_rating": est} for lv, est in plan.table],
        "songs": songs,
        "focus_used": focus_used,
        "focus_fallback_bands": fallback_bands,
        "avg_available": any_avg,
        "batch": batch,
        "skipped_seen": len(seen_before),
        "excluded_titles": explicit_titles,
        "tiers_exhausted": tiers_exhausted,
        "tier_remaining": tier_remaining,
        "plan_text": plan_text,
        "note": (
            "plan_text 必须原样呈现；候选曲目是工具从库里筛的真实谱面（已按地区收录过滤），"
            "分档按**全服达成率**（≥100% 稳区 / 99–100% 主练 / ＜99% 挑战），"
            "档内按全服达成率与拟合定数排序。不得改动顺序、不得替换或编造，"
            "也不得把未收录曲目说成可玩。"
            "另外：current_rating 是**调用方传进来的**。如果这个数字不是用户亲口给的"
            "（例如只说了「能打 13 级」这类等级描述），回答开头必须先写「按你给的等级估算」，"
            "并请对方补充准确 Rating —— 推算值不能当成用户实测分直接报。"
            "用户说「这些都会了 / 再推荐几首 / 换一批」时直接再调一次本工具（参数可相同）："
            "本会话已推过的曲目会被自动跳过，batch/skipped_seen/tier_remaining 反映进度；"
            "tiers_exhausted 里的档位要如实说「这一档已经推完」，不要拿旧曲目凑数、也不要自己编。"
            "只有用户明确说「重新推荐 / 从头来」才传 fresh=true。"
        ),
    }
