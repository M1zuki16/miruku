"""查曲、定数反查、全库统计（`miruku.agent.tools` 包内实现）。

保证：返回的定数都带来源（`level_source` / `level_source_policy`）。国服按
「水鱼 → KB 国服覆盖 → KB 日服基线」解析，其它服按各自覆盖或基线；收录状态逐字符照抄官网
（`docs/data.md §4.6`），不在这里重判。
不负责：不算 Rating、不判配练档、不写面向用户的措辞。

字段缺失一律给 `null` / `false`，不回 `0`：上层要能区分「没查到」和「值就是 0」。
"""

from __future__ import annotations

from typing import Any

from ...domain import content_safety
from ...domain.models import Sheet
from ...store import df_merge, repo
from . import ToolContext, _clamp, _clip, _norm_server

#: `song_detail` 每次展示的别名条数上限；完整条数另给 `alias_count`，不在这里少算。
ALIAS_DISPLAY_LIMIT = 3


def _sheet_dict(s: Sheet) -> dict[str, Any]:
    # 官网把无署名谱师写成 "-"；原样回给模型会被读成「没查到」，统一改成「无署名」
    designer = s.note_designer if s.note_designer not in ("", "-") else "无署名"
    return {
        "title": s.title,
        "type": s.type.upper(),
        "difficulty": repo.DIFFICULTY_CN.get(s.difficulty, s.difficulty),
        "color": repo.DIFFICULTY_COLOR.get(s.difficulty, ""),
        "level": s.level,
        # level-contract: fallback — 基线裸值；对外须经 `_sheet_dict_df` 覆盖，否则绕过水鱼
        "internal_level": s.internal_level,
        # 物量缺失给 null 而不是 0：0 会被读成「这首歌没有音符」
        "note_count": s.note_count,
        "note_designer": designer,
        "version": s.version,
        "release_date": s.release_date,
        "servers": s.server_text,
        "playable_cn": s.playable_cn,
        "delisted": s.is_delisted,
        "is_special": s.is_special,
    }


def _sheet_dict_df(ctx: ToolContext, title: str, s: Sheet, server: str = "cn") -> dict[str, Any]:
    """在 `_sheet_dict` 之上按服务器解析定数。

    `server='cn'` 走水鱼 → KB 国服覆盖 → KB 日服基线；`intl` 走 KB 国际服覆盖或基线；
    `jp` / `usa` 只有 KB 日服基线。同时给 `levels_by_server`，让回答能写清「国服 14.2 /
    日服 14.3」——分服定数不同是常态，混着说就是错一个档。
    """
    item = _sheet_dict(s)
    res = df_merge.resolve_sheet(ctx.conn, s, server)
    if res is None:
        return item
    if res.internal_level is not None:
        item["internal_level"] = res.internal_level
    if res.level_text:
        item["level"] = res.level_text
    item.update(res.as_dict)
    return item


def _level_sort_key(text: str) -> tuple[float, int]:
    """等级文本排序键：`13` < `13+` < `14`。解析不了的一律排最后，不抛错。"""
    raw = str(text or "").strip()
    plus = 1 if raw.endswith("+") else 0
    try:
        return float(raw.rstrip("+")), plus
    except ValueError:
        return (999.0, 0)


def _delta_vs_baseline(
    dist_map: dict[str, int | None],
    baseline: dict[str, int | None],
) -> dict[str, int]:
    """按等级文本算「该服分布 − KB 基线」的差；缺值的等级按 0 计（`int - None` 会抛 TypeError）。"""
    delta: dict[str, int] = {}
    for text in set(dist_map) | set(baseline):
        new = dist_map.get(text) or 0
        old = baseline.get(text) or 0
        if new != old:
            delta[text] = new - old
    return delta


def _sheet_stats(ctx: ToolContext, difficulty: str | None = None, server: str | None = None) -> dict[str, Any]:
    """全库按难度与等级的统计，回答「紫谱多少张」「白谱最高定数」这类问题。

    `server` 缺省取 `ctx.region_server`，等级分布随服务器变化；`count` 与
    `sum_of_levels` 必须相等，相等才算统计自洽（宴谱是独立难度，不在任何一档里）。
    """
    server = _norm_server(server or ctx.region_server or "cn")
    counts = {
        r["difficulty"]: r["c"]
        for r in ctx.conn.execute("SELECT difficulty, COUNT(*) c FROM sheets GROUP BY difficulty")
    }
    if difficulty:
        key = difficulty.strip().lower()
        alias_map = {"绿谱": "basic", "黄谱": "advanced", "红谱": "expert", "紫谱": "master", "白谱": "remaster"}
        key = alias_map.get(key, key)
        rows = ctx.conn.execute(
            "SELECT level, COUNT(*) c FROM sheets WHERE difficulty = ? GROUP BY level",
            (key,),
        ).fetchall()
        baseline = {(r["level"] or ""): r["c"] for r in rows}
        resolved = df_merge.text_distribution(ctx.conn, key, server)
        dist_map = resolved or baseline
        dist = [
            {"level": text, "count": n}
            for text, n in sorted(dist_map.items(), key=lambda kv: _level_sort_key(kv[0]))
        ]
        out: dict[str, Any] = {
            "difficulty": key,
            "server": server,
            "count": counts.get(key, 0),
            "level_distribution": dist,
            "sum_of_levels": sum(d["count"] for d in dist),
            "note": "count 与 sum_of_levels 必须相等；宴谱是独立难度，不在此列。回答时直接引用，不要自己做加法。",
        }
        if resolved is not None:
            out["level_source_policy"] = (
                "等级文本按该服口径解析：" + ("水鱼(国服) > KB 国服覆盖 > KB 日服基线" if server == "cn" else f"KB {server} 覆盖/基线")
            )
            delta = _delta_vs_baseline(dist_map, baseline)
            if delta:
                out["level_distribution_delta_vs_kb"] = delta
        return out
    return {"counts": counts, "total": sum(counts.values()), "server": server}


def _search_songs(ctx: ToolContext, keyword: str, limit: int = 5) -> dict[str, Any]:
    """按曲名 / 别名 / 错字找候选。只有 `found=false` 才代表库里确实没有。"""
    limit = _clamp(limit, 1, 20, 5)
    keyword = _clip(keyword)
    found = repo.find_songs(ctx.conn, keyword, limit=limit, index=ctx.alias_index())
    return {
        "found": bool(found),
        "count": len(found),
        "candidates": [
            {"title": c.title, "score": c.score, "reason": c.reason, "song_id": c.song_id}
            for c in found
        ],
        "note": (
            "只有 found=false 才能回答没找到；否则必须让用户确认是哪一首。"
            "用户说的对象在库里对不上时（例如「另一个版本」），不要替他猜是哪一种，"
            "也不要自行补充推测信息；列出全部候选并请对方给出准确曲名。"
        ),
    }


def _song_detail(ctx: ToolContext, title: str, difficulty: str | None = None, server: str | None = None) -> dict[str, Any]:
    """查一首歌的事实与谱面，可按难度过滤；同名曲全部返回，不静默取第一条。

    曲名没精确命中时先做一次模糊/别名解析，命中分数 ≥ 0.9 就用标准曲名重查，
    减少「明明库里有、模型却说没找到」这一类回答。
    """
    title = _clip(title)
    srv = _norm_server(server or ctx.region_server or "cn")
    resolved_from: str | None = None
    songs = repo.get_songs(ctx.conn, title)
    if not songs:
        cands = repo.find_songs(ctx.conn, title, limit=3, index=ctx.alias_index())
        if cands and cands[0].score >= 0.9:
            songs = repo.get_songs(ctx.conn, cands[0].title)
            resolved_from = cands[0].title
        if not songs:
            return {
                "found": False,
                "hint": "曲名未精确命中；可先用 search_songs 让用户确认",
                "candidates": [{"title": c.title, "score": c.score} for c in cands],
            }

    # 同名曲（Link / [協]青春コンプレックス…）全部返回，让模型列候选而不是取第一条
    out: dict[str, Any] = {
        "found": True,
        "server": srv,
        "duplicate_count": len(songs),
        "songs": [],
        "note": "servers 必须逐字符照抄；空串表示全服下架；谱师「无署名」表示原谱没有署名。release_date 是日服上线日，国服上线日暂无结构化数据，不要拿它冒充国服日期。定数是分服的：internal_level 是本次查询服务器（server）的值，levels_by_server 给出各服值，不要混用。查不到用户点名的对象时，把这首歌的谱面按难度列全，并请对方给出准确曲名或难度名；不要用推测性说法代替事实。",
    }
    for song in songs:
        sheets = list(song.sheets)
        diff_found = True
        if difficulty:
            key = difficulty.strip().lower()
            alias_map = {"绿谱": "basic", "黄谱": "advanced", "红谱": "expert", "紫谱": "master", "白谱": "remaster", "remaster": "remaster"}
            key = alias_map.get(key, key)
            filtered = [s for s in sheets if s.difficulty == key or s.level == difficulty or s.difficulty == difficulty]
            diff_found = bool(filtered)
            sheets = filtered
        # 别名出口过滤：不雅词与注入串不下发给模型。
        # 展示只给前 3 条，另给 `alias_count` 供模型说明「共 N 个」。
        safe_aliases, dropped_aliases = content_safety.filter_aliases(song.aliases, limit=1000)
        item = {
            "title": song.title,
            "artist": song.artist,
            "version": song.version,
            "bpm": song.bpm,
            "aliases": safe_aliases[:ALIAS_DISPLAY_LIMIT],
            "alias_count": len(safe_aliases) + dropped_aliases,
            "cn_version": repo.cn_version(ctx.conn, song.id),
            "sheets": [_sheet_dict_df(ctx, song.title, s, srv) for s in sheets],
        }
        if dropped_aliases:
            item["aliases_filtered"] = dropped_aliases
            item["aliases_note"] = "部分别名因内容安全未展示；不要追问或复述"
        if difficulty:
            item["difficulty_found"] = diff_found
            item["available_difficulties"] = sorted({s.difficulty for s in song.sheets}, key=lambda d: repo._diff_rank(d))
        out["songs"].append(item)

    if any("level_source" in sh for item in out["songs"] for sh in item["sheets"]):
        out["level_source_policy"] = (
            f"定数口径按服务器：server={srv}。国服(cn) = 水鱼 > KB 国服覆盖 > KB 日服基线；"
            "日服(jp)/国际服(intl) 用各自 KB 覆盖或基线（水鱼只有国服数据）。"
            "回答里必须写明说的是哪个服；带 level_conflict 的已取水鱼值，kb_cn_internal_level 是本地原值。"
        )

    # 单曲场景的兼容字段：旧调用方读顶层，不读 songs[0]
    first = out["songs"][0]
    out.update({k: first[k] for k in ("title", "artist", "version", "bpm", "aliases", "cn_version", "sheets")})
    if difficulty and not first.get("difficulty_found"):
        out["note"] += " 用户问的难度在这首歌里不存在，请如实说明并列出全部难度。"
    if resolved_from and resolved_from != title:
        out["resolved_from_alias"] = resolved_from
        out["note"] += f"（已将「{title}」解析为标准曲名「{resolved_from}」）"
    return out


def _level_lookup(
    ctx: ToolContext, internal_level: float, include_special: bool = False, server: str | None = None
) -> dict[str, Any]:
    """定数反查：按用户要查的服务器判归属，国服下水鱼值优先。

    `server=cn` 的结果里会含「国服未收录」的谱面，所以另给 `playable_cn` /
    `not_playable_cn` 两个计数。少了这两个数，「国服定数 14.8 有 27 张」会被当成
    「国服能玩 27 张」——收录与定数是两件事，见 `docs/data.md §4.6`。
    """
    srv = _norm_server(server or ctx.region_server or "cn")
    pairs = df_merge.members_at_level(ctx.conn, float(internal_level), include_special=include_special, server=srv)
    rows = [_sheet_dict_df(ctx, sheet.title, sheet, srv) for sheet, _res in pairs]
    policy = (
        "定数按 水鱼(国服) > KB 国服覆盖 > KB 日服基线 解析；已剔除被水鱼改到别档的旧值。"
        if srv == "cn"
        else f"定数按 KB {srv} 服覆盖/基线解析（水鱼只有国服数据，不参与）。"
    )
    playable = sum(1 for r in rows if r.get("playable_cn")) if srv == "cn" else None
    out: dict[str, Any] = {
        "level": internal_level,
        "server": srv,
        "count": len(rows),
        "include_special": include_special,
        "rows": rows,
        "level_source_policy": policy,
        "note": (
            "count 与 rows 长度一致；这是确定性全量结果，不得写「可能不完整」。"
            "入参 internal_level 就是**定数本身**（不是等级标签、也不是另一张谱面的定数）："
            "如果用户的问法把定数当成待查对象（例如「定数 13.7 的定数是多少」），"
            "先指出这是自指/循环的提问（13.7 本身就是定数），再按需给出反查结果。"
        ),
    }
    if srv == "cn":
        out["playable_cn"] = playable
        out["not_playable_cn"] = len(rows) - int(playable or 0)
        if playable != len(rows):
            out["note"] += (
                f" 其中 {len(rows) - int(playable or 0)} 张国服未收录："
                "回答时必须说明「按国服定数反查含全库，其中 N 张国服暂时玩不到」，"
                "不能说成「国服有 N+M 张」。"
            )
    if include_special:
        out["note"] += " 含宴谱（宴谱是独立难度，不计入 Rating）。"
    return out


def _resolve_alias(ctx: ToolContext, keyword: str, limit: int = 5) -> dict[str, Any]:
    """把外号 / 梗名 / 罗马音当查询词走同一条候选查找；不解释「为什么算命中」。"""
    limit = _clamp(limit, 1, 20, 5)
    keyword = _clip(keyword)
    found = repo.find_songs(ctx.conn, keyword, limit=limit, index=ctx.alias_index())
    return {
        "found": bool(found),
        "candidates": [
            {"title": c.title, "score": c.score, "reason": c.reason} for c in found
        ],
    }
