"""视频、情报、机厅、知识库四类工具（`miruku.agent.tools` 包内实现）。

保证：适配器失败都收成 `ok=false` / `available=false` 加一句现状说明，异常原文不外传；
「查不到」就是查不到，不补数据。
不负责：不改写检索结果、不混用数据源。版本与活动情报分两层：官方层（两个 B 站官号 +
maimai 官网情报站）为准，第三方层（B 站资讯 UP、百科快照）只作补充且必须标注；
机厅只来自 BEMANICN 地图，百科只作背景——数值一律走查谱与算分工具（`docs/data.md §2.2`）。
"""

from __future__ import annotations

from typing import Any

from . import ToolContext, _clamp, _clip

#: 百科能答的范围：术语、判定规则、游戏机制、分服差异、版本沿革。
#: 任何数值（定数、物量、收录、Rating、规模、当前版本）都必须走查谱与算分工具，
#: 这是 `docs/data.md §2.2` 的规定，没有例外。
_WIKI_NOTE = (
    "来自第三方百科快照（萌娘百科 / Fandom），已结构化入库：术语、判定规则、游戏机制、"
    "国服与日服差异、版本沿革**可以**作为非数值事实回答，引用时标「百科：<站点> · <小节>」并给出处链接；"
    "但**任何数值**（定数、物量、收录、Rating、规模、当前版本）必须改走查谱/算分工具，禁止引用本条目数值；"
    "最新消息 / 活动 / 新曲走 web_search：官方源（两个 B 站官号、maimai 官网情报站）为准，"
    "B 站资讯 UP 与百科快照只作补充、要标「第三方，未核实」。"
)

#: 情报来源分层口径：工具返回里的 `policy` 与提示词说的是同一条，两处不一致模型就会挑一个执行。
_INTEL_POLICY = (
    "官方层（B站两个官号、maimai 官网情报站）为准；第三方层（B站资讯 UP、百科快照）只作补充，"
    "引用必须标「第三方，未核实」；两层冲突以官方为准"
)


def _video_query(ctx: ToolContext, song: str = "", nickname: str = "", difficulty: str = "", kind: str = "") -> dict[str, Any]:
    """生成 B 站检索关键词（主关键词 / 兜底 / 短名 / 手打型），只拼字符串，不发请求。"""
    from ...domain import video as video_domain

    q = video_domain.build_video_query(song, nickname, difficulty, kind)
    return {
        "primary": q.primary,
        "fallback": q.fallback,
        "short": q.short,
        "typed": q.typed,
        "search_url": q.url,
        "text": q.text(),
        "note": "按 primary→fallback→short→typed 顺序检索；全部无结果再给 search_url，并说明 B 站检索暂时不可用。",
    }


def _bilibili_search(ctx: ToolContext, keyword: str, limit: int = 5) -> dict[str, Any]:
    """真搜 B 站视频；失败只回搜索链接，并明说没搜到，不假装有结果。"""
    limit = _clamp(limit, 1, 10, 5)
    keyword = _clip(keyword)
    from ...adapters.bilibili import BilibiliError, search_url

    try:
        items = ctx.bili_search(keyword, limit=limit)
    except BilibiliError:
        # 适配器异常原文不透传：里面可能带请求 ID 与风控细节，转述给用户没有任何用处
        return {"ok": False, "keyword": keyword, "error": "B站检索暂时不可用", "search_url": search_url(keyword),
                "note": "B站检索暂时不可用：只能给搜索链接，不得声称已经搜到视频。"}
    return {
        "ok": True,
        "keyword": keyword,
        "search_url": search_url(keyword),
        "items": [
            {"title": it.title, "author": it.author, "url": it.url, "play": it.play, "duration": it.duration}
            for it in items
        ],
        "note": "标题必须能对上 maimai/舞萌 或曲名；混入其他游戏同名曲要剔除并说明。",
    }


def _web_search(ctx: ToolContext, query: str, limit: int = 5) -> dict[str, Any]:
    """情报检索：官方层为准，第三方层只作补充。

    官方层是两个 B 站官号（国服 `481648327` / 日服 `552507635`）加 maimai 官方情报站
    （`info-maimai.sega.jp`）；第三方层是 B 站非官号资讯 UP 与百科快照出处。

    两层各自降级：官方取不到就不拿第三方冒充官方，第三方取不到也只标那层不可用。
    一层都没结果才回 `ok=false`，回答只能说「没查到」。
    """
    limit = _clamp(limit, 1, 10, 5)
    query = _clip(query)

    from ...adapters.intel_sources import OFFICIAL_SITE
    from ...adapters.official_intel import account_lines

    channels = [
        {"name": a["account"], "server": a["server"], "url": a["space"]}
        for a in account_lines()
    ] + [{"name": "maimai 官方情报站", "server": "日服", "url": OFFICIAL_SITE + "/"}]

    data = ctx.intel_search(query, limit=limit)
    hits = data.get("hits") or []
    sources = data.get("sources") or []

    if not hits:
        return {"ok": False, "query": query,
                "error": "官方与第三方情报源都没有取到内容",
                "policy": _INTEL_POLICY,
                "sources": sources,
                "official_channels": channels,
                "note": "只说没查到，不得改用其它站点或编造结果；可给出官方渠道链接让用户自查。"}

    return {
        "ok": True,
        "query": query,
        "policy": _INTEL_POLICY,
        "sources": sources,
        "official_channels": channels,
        "results": [
            {
                "tier": h.tier,
                "source": h.source,
                "title": h.title,
                "url": h.url,
                "snippet": h.snippet,
                "date": h.pubdate,
                "site": h.site,
                "account": h.account,
                "matched": h.matched,
            }
            for h in hits
        ],
        "background": data.get("background") or [],
        "note": "引用写清「来源 + 发布日期 + 层级」：官方层可直接引用；第三方层必须标「第三方，未核实」；"
                "两层冲突以官方为准。`matched=false` 只是该源最近内容、不代表与问题相关，要照实说明；"
                "官方没发就说「官方暂无相关情报」，不把第三方说成官方。",
    }


def _arcade_lookup(
    ctx: ToolContext, city: str = "", keyword: str = "", limit: int = 5, only_maimai: bool = True
) -> dict[str, Any]:
    """机厅查询：数据来自 BEMANICN 街机地图（`map.bemanicn.com`）的本地索引。

    与情报检索的分工：版本 / 活动 / 赛事走 `_web_search`（官方层为准、第三方层补充），机厅 / 店铺 / 机台
    走这里。索引缺失时返回 `available=false` 并提示先跑 `scripts/arcade_sync.py`——
    没有索引就没有店名地址可给，编一个比返回空更糟。
    """
    from ...adapters import bemanicn
    from ...config import get_settings

    limit = _clamp(limit, 1, 10, 5)
    city = _clip(city, 40)
    keyword = _clip(keyword, 60)
    settings = ctx.settings or get_settings()
    path = settings.arcade_index_path
    shops = bemanicn.load_index(path)
    if not shops:
        return {
            "available": False,
            "note": "本机还没有机厅索引；先运行 `uv run python scripts/arcade_sync.py` 同步 "
                    "BEMANICN 街机地图（map.bemanicn.com）。未同步时不要编造店名/地址/机台数。",
        }
    rows = bemanicn.search_index(
        shops, city=city, keyword=keyword, only_maimai=only_maimai, only_open=True, limit=limit
    )
    meta = bemanicn.index_meta(path)
    return {
        "available": True,
        "source": "BEMANICN 街机地图（map.bemanicn.com）",
        "index_updated_at": meta.get("fetched_at", ""),
        "query": {"city": city, "keyword": keyword},
        "count": len(rows),
        "shops": [
            {
                "name": s.get("name"),
                "city": s.get("city"),
                "county": s.get("county"),
                "address": s.get("address"),
                "maimai_count": s.get("maimai_count"),
                "maimai": [
                    {"version": a.get("version"), "quantity": a.get("quantity"), "coin": a.get("coin")}
                    for a in (s.get("arcades") or []) if int(a.get("title_id") or 0) == 1
                ],
                "hours": f"{s.get('start_time')}-{s.get('end_time')}"
                if s.get("start_time") or s.get("end_time")
                else "",
                "url": s.get("url"),
            }
            for s in rows
        ],
        "note": "机台/营业信息由玩家维护，可能滞后；回答时注明来源「BEMANICN 街机地图」与索引更新时间。",
    }


def _kb_search(ctx: ToolContext, query: str, k: int = 5, scope: str = "rules") -> dict[str, Any]:
    """规则语料（默认）或第三方百科背景，两路分开检索、互不兜底。

    `scope=rules`：收录规则 / B50 修订 / 高频问答 / 别名由来。
    `scope=wiki`：第三方百科（系列 / 玩法 / 术语 / 版本沿革），只作非数值事实的来源。
    弱相关查询不会因为「规则没命中」就落到百科，否则任意中文都能 found=true。

    百科里的数字不采用（`docs/data.md §2.2`）；命中条目带 `source_url` / `license`，
    引用时要标成「百科背景」。「语料没装」与「没命中」是两种返回，不能都说成「查不到」。
    """
    k = _clamp(k, 1, 10, 5)
    query = _clip(query)
    want = str(scope or "rules").strip().lower()
    if want not in ("rules", "wiki"):
        want = "rules"

    if want == "wiki":
        # 先查已结构化入库的百科事实（术语/机制/分服差异/版本沿革），查不到才回落原文 BM25。
        # 结构化字段是按小节人工映射过的，比原文切片更适合直接引用。
        structured: list[dict[str, Any]] = []
        if ctx.conn is not None:
            from ...store import wiki_repo

            structured = wiki_repo.search(ctx.conn, query, k=k)
        if structured:
            return {"found": True, "scope": want, "corpus": "wiki", "hits": structured,
                    "note": _WIKI_NOTE}
        if ctx.wiki is None or not ctx.wiki.docs:
            return {"found": False, "scope": want, "corpus": "", "hits": [],
                    "note": "百科语料未安装（data/wiki/SOURCES.json 缺失或为空）"}
        hits = ctx.wiki.search(query, k=k)
    else:
        if ctx.kb is None:
            return {"found": False, "scope": want, "corpus": "", "hits": [], "note": "知识库未加载"}
        hits = ctx.kb.search(query, k=k)

    if not hits:
        return {
            "found": False,
            "scope": want,
            "corpus": want,
            "hits": [],
            "note": (
                "没有命中：不要把别的条目当答案，也不要自己总结成规则。"
                "尤其**不要就此下结论说「查不到」**——如果用户问的是曲名 / 外号 / 梗名，"
                "规则语料本来就查不到，必须改用 resolve_alias 或 search_songs 查；"
                "只有那些工具也确认没命中，才能回答查不到。"
            ),
        }

    if want == "rules":
        return {
            "found": True,
            "scope": want,
            "corpus": "rules",
            "hits": [
                {"source": d.source, "heading": d.heading, "text": d.text[:600], "score": round(s, 3)}
                for d, s in hits
            ],
            "note": (
                "引用规则时保留条目里的**原词**，不要换成近义词：例如总分是各项「求和」"
                "（不是取平均、也不是「总和」这类泛化说法）；"
                "B15 是「当前版本新增」的谱面，不是「上一版本」。"
                "拿不准就把条目原句贴出来再解释。"
            ),
        }

    meta = ctx.wiki_sources or {}
    rows = []
    for d, s in hits:
        m = meta.get(d.source) or {}
        rows.append({
            "source": d.source,
            "source_title": m.get("title", ""),
            "source_url": m.get("captured_url") or m.get("requested_url", ""),
            "license": m.get("license", ""),
            "heading": d.heading,
            "text": d.text[:600],
            "score": round(s, 3),
        })
    return {
        "found": True,
        "scope": want,
        "corpus": "wiki",
        "hits": rows,
        "note": _WIKI_NOTE,
    }
