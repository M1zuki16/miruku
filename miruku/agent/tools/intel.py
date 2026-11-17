"""视频、情报、机厅、知识库四类工具（`miruku.agent.tools` 包内实现）。

保证：适配器失败都收成 `ok=false` / `available=false` 加一句现状说明，异常原文不外传；
「查不到」就是查不到，不换源、不补数据。
不负责：不改写检索结果、不混用数据源。版本与活动情报只来自两个 B 站官号，机厅只来自
BEMANICN 地图，百科只作背景——数值一律走查谱与算分工具（`docs/data.md §2.2`）。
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
    "最新消息 / 活动 / 新曲以官号情报为准。"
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
    """情报检索：只查两个 B 站官号，通用搜索引擎不在这套工具里。

    数据源只有两个：
    - 国服：舞萌DX `space.bilibili.com/481648327`
    - 日服：舞萌でらっくす公式 `space.bilibili.com/552507635`

    取不到就返回 `ok=false`，回答只能说「没查到」——换别的站点或编一条都不行。
    """
    from ...adapters.official_intel import OfficialIntelError, account_lines

    limit = _clamp(limit, 1, 10, 5)
    query = _clip(query)
    accounts = account_lines()

    try:
        results = ctx.web_search(query, limit=limit)
    except OfficialIntelError:
        # 同上：只给结论，不把异常类名与风控串交给模型转述
        return {"ok": False, "query": query,
                "error": "官号情报暂时取不到（网络或风控）",
                "official_only": True,
                "accounts": accounts,
                "note": "只说没查到，不得改用其它站点或编造结果；可给出两个官号主页链接让用户自查。"}
    return {
        "ok": True,
        "query": query,
        "official_only": True,
        "accounts": accounts,
        "results": [
            {"title": r.title, "url": r.url, "snippet": r.snippet,
             "account": r.account, "server": r.server, "date": r.pubdate}
            for r in results
        ],
        "note": "情报只来自这两个官号；引用时写清「账号 + 发布日期」，与问题无关就直说没找到。",
    }


def _arcade_lookup(
    ctx: ToolContext, city: str = "", keyword: str = "", limit: int = 5, only_maimai: bool = True
) -> dict[str, Any]:
    """机厅查询：数据来自 BEMANICN 街机地图（`map.bemanicn.com`）的本地索引。

    与情报检索的分工：版本 / 活动 / 赛事走 `_web_search`（两个 B 站官号），机厅 / 店铺 / 机台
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
