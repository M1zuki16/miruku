"""情报源分层：官方源为准，第三方源只作补充，各自独立降级。

两层的分工是固定的，不互相兜底：

| 层 | 来源 | 用途 |
|---|---|---|
| 官方 `official` | B 站两个官号（国服 / 日服）、maimai 官网情报站 `info-maimai.sega.jp` | 版本、新曲、活动、赛事；冲突时以本层为准 |
| 第三方 `third_party` | B 站非官号资讯 UP、本地百科快照（萌娘百科 / Fandom） | 补充细节与背景；必须标注「第三方，未核实」 |

保证：每条结果带 `tier` / `source` / 日期；一个源挂掉不影响另一个源，
官号挂了也不会把第三方顶成官方。取不到就如实标该源不可用，不编条目。
不负责：不判断情报与问题的相关性（关键词只用于过滤与排序）、不改写标题与摘要、
不把百科快照当最新情报（它带抓取日期，只作背景）。数值口径仍走查谱与算分工具
（`docs/data.md §2.2`）。

新增源等于改情报口径：要同步改提示词、`docs/data.md §2.3` 与 `tests/unit/test_intel_sources.py`。
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .bilibili import UA, BilibiliError, _strip_em
from .official_intel import OFFICIAL_ACCOUNTS, OfficialIntelError, search_official

TIER_OFFICIAL = "official"
TIER_THIRD_PARTY = "third_party"

#: 官方情报站（WordPress）：`articlesRest` 免鉴权返回最新文章列表。
#: `/wp-json/wp/v2/posts` 与 `/wp-json/` 都要 401，不能用。
OFFICIAL_SITE = "https://info-maimai.sega.jp"
OFFICIAL_SITE_API = f"{OFFICIAL_SITE}/wp-json/thistheme/v1/articlesRest"

#: B 站社区结果的准入条件：标题/简介必须同时含「舞萌向」与「情报向」词。
#: 只放宽其中一边，搜索结果就会塞满谱面手元与无关视频。
MAIMAI_TOKENS = ("舞萌", "maimai", "maimai dx", "mai mai")
INTEL_TOKENS = (
    "情报", "速报", "前瞻", "预告", "更新", "版本", "新曲", "活动", "联动",
    "赛事", "公告", "上架", "下架", "追加", "開催", "开催",
)

#: 社区结果缓存：关键词 → (抓取时间戳, 条目)。B 站搜索有风控，短时间内不重复打。
_CACHE_TTL = 300.0
_SITE_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_COMMUNITY_CACHE: dict[str, tuple[float, list[IntelHit]]] = {}


class IntelSourceError(RuntimeError):
    """某个情报源取不到内容：网络失败、风控或结构变化。由调用方按源降级。"""


@dataclass(frozen=True)
class IntelHit:
    """一条情报结果。`tier` 决定回答里能不能当权威引用。"""

    title: str
    url: str
    snippet: str
    tier: str
    source: str  # 展示名：官号名 / 情报站 / B站 UP 名
    site: str
    pubdate: str = ""  # YYYY-MM-DD；取不到给空串，不填当天
    account: str = ""
    uid: int = 0
    via: str = ""  # bilibili-space / bilibili-search / official-site
    #: 关键词是否真的命中。`False` 表示「这是该源最近内容，没直接提到问题」，
    #: 回答里必须这么说明，不能当成相关证据。
    matched: bool = True


@dataclass
class SourceState:
    """一个情报源本轮的状态，直接序列化进工具返回值。"""

    id: str
    tier: str
    name: str
    ok: bool
    count: int = 0
    note: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "tier": self.tier,
            "name": self.name,
            "ok": self.ok,
            "count": self.count,
        }
        if self.note:
            out["note"] = self.note
        out.update(self.extra)
        return out


#: 离线与测试夹具：官方站一条，第三方社区一条
MOCK_SITE_ITEMS: list[IntelHit] = [
    IntelHit(
        title="【maimai】新曲追加のお知らせ（官方站夹具）",
        url=f"{OFFICIAL_SITE}/99999/",
        snippet="官方情报站：新曲追加与活动日程（夹具数据，非真实）",
        tier=TIER_OFFICIAL,
        source="maimai 官方情报站",
        site="info-maimai.sega.jp",
        pubdate="2026-12-04",
        via="official-site",
    )
]
MOCK_COMMUNITY_ITEMS: list[IntelHit] = [
    IntelHit(
        title="【舞萌DX】本周更新速报（第三方夹具）",
        url="https://www.bilibili.com/video/BV1zz411c7mF",
        snippet="第三方 UP 主整理：版本更新与联动活动（夹具数据，非真实）",
        tier=TIER_THIRD_PARTY,
        source="B站 UP：示例资讯号",
        site="bilibili.com",
        pubdate="2026-12-05",
        account="示例资讯号",
        uid=100000001,
        via="bilibili-search",
    )
]


def _fmt_date(value: Any) -> str:
    """秒级时间戳 → `YYYY-MM-DD`；异常值给空串，不猜日期。"""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(value)))
    except (TypeError, ValueError, OSError):
        return ""


def _fmt_jp_date(text: str) -> str:
    """`2026年12月7日` → `2026-12-07`；认不出就返回空串。"""
    m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", str(text or ""))
    if not m:
        return ""
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


#: 疑问/功能词二元组：它们出现在任何句子里，拿去匹配只会制造「命中」。
_STOP_BIGRAMS = frozenset(
    {
        "有什", "什么", "怎么", "这周", "最近", "本周", "最新", "是否", "可以", "多少",
        "哪些", "一个", "我们", "你们", "他们", "不会", "不是", "没有", "现在", "今天",
        "明天", "昨天", "请问", "告诉", "知道", "一下", "东西", "这个", "那个", "哪个",
        "的话", "就是", "还是", "还有", "但是", "因为", "所以", "如果", "应该", "存在",
        "完全", "想问", "求问",
    }
)


def _tokens(text: str) -> list[str]:
    """查询词切分：拉丁词 + 中文整串 + 中文二元组（不分词，bigram 够用）。

    单字不入 token（「新」「曲」会命中一切标题），功能词二元组也不入
    （「什么」「存在」在说明文字里到处都是，命中不等于相关）。
    """
    out: list[str] = []
    for part in re.split(r"[\s,，。.、/|:：!！?？~～\-]+", (text or "").strip().lower()):
        if not part:
            continue
        out.extend(re.findall(r"[a-z0-9]+", part))
        cjk = "".join(ch for ch in part if "\u4e00" <= ch <= "\u9fff")
        if len(cjk) >= 2:
            out.append(cjk)
            out.extend(cjk[i : i + 2] for i in range(len(cjk) - 1))
    seen: list[str] = []
    for t in out:
        if not t or t in seen:
            continue
        if len(t) == 2 and t in _STOP_BIGRAMS:
            continue
        seen.append(t)
    return seen


def _hit_tokens(tokens: list[str], *fields: str) -> bool:
    """任一 token 命中任一字段即算命中；没有 token 时视为命中（看最近内容）。"""
    if not tokens:
        return True
    blob = " ".join(f or "" for f in fields).casefold()
    return any(t in blob for t in tokens)


def _is_official_uid(uid: Any) -> bool:
    try:
        return int(uid) in OFFICIAL_ACCOUNTS
    except (TypeError, ValueError):
        return False


def _get_json(url: str, timeout: float) -> Any:
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Accept": "application/json, text/html;q=0.8"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_official_site(timeout: float) -> list[dict[str, Any]]:
    """官方情报站文章列表；结构不对（不是 list）就抛 `IntelSourceError`。"""
    try:
        data = _get_json(OFFICIAL_SITE_API, timeout)
    except (OSError, ValueError) as exc:
        raise IntelSourceError(f"官方情报站不可用: {exc.__class__.__name__}") from exc
    if not isinstance(data, list):
        raise IntelSourceError("官方情报站返回结构不是列表")
    rows = [r for r in data if isinstance(r, dict) and r.get("title") and r.get("permalink")]
    if not rows:
        raise IntelSourceError("官方情报站暂无文章")
    return rows


def search_official_site(
    keyword: str = "", limit: int = 5, *, mock: bool = False, timeout: float = 8.0
) -> list[IntelHit]:
    """官方情报站：按发布日期倒序给最近 `limit` 篇，`matched` 只标明关键词是否命中。

    不按关键词挑旧文：站内公告常带「更新」二字（维护补偿、故障说明），按关键词排序会把
    半年前的维护公告排到「本周有什么更新」前面。情报问题先看日期，再看是否相关。
    """
    limit = max(1, min(int(limit), 10))
    if mock:
        return MOCK_SITE_ITEMS[:limit]

    cached = _SITE_CACHE.get("all")
    if cached and (time.time() - cached[0]) < _CACHE_TTL:
        rows = list(cached[1])
    else:
        rows = _fetch_official_site(timeout)
        _SITE_CACHE["all"] = (time.time(), list(rows))

    tokens = _tokens(keyword)
    # 接口当前按时间倒序返回，但不写死这个假设：显式排序，空日期排最后
    ordered = sorted(
        rows, key=lambda r: _fmt_jp_date(str(r.get("date") or "")), reverse=True
    )
    return [
        IntelHit(
            title=_strip_em(str(r.get("title") or ""))[:120],
            url=str(r.get("permalink") or ""),
            snippet=_strip_em(str(r.get("desc") or ""))[:160],
            tier=TIER_OFFICIAL,
            source="maimai 官方情报站",
            site="info-maimai.sega.jp",
            pubdate=_fmt_jp_date(str(r.get("date") or "")),
            via="official-site",
            matched=_hit_tokens(tokens, str(r.get("title") or "")),
        )
        for r in ordered[:limit]
    ]


def _community_query(keyword: str) -> str:
    """社区检索词必须带舞萌向词，否则搜出来的是整站视频。"""
    kw = (keyword or "").strip()
    head = kw.casefold()
    if any(t in head for t in MAIMAI_TOKENS):
        return kw
    return f"舞萌DX {kw}".strip()


def search_community(
    keyword: str = "", limit: int = 3, *, mock: bool = False, timeout: float = 8.0
) -> list[IntelHit]:
    """B 站非官号资讯 UP 的补充情报。

    只收「标题/简介同时含舞萌向词与情报向词」的视频，且排除两个官号——
    官号内容由官方层负责，这里再收一遍会让同一件事出现两个来源。
    """
    limit = max(1, min(int(limit), 5))
    if mock:
        return MOCK_COMMUNITY_ITEMS[:limit]

    query = _community_query(keyword)
    cached = _COMMUNITY_CACHE.get(query)
    if cached and (time.time() - cached[0]) < _CACHE_TTL:
        return list(cached[1])[:limit]

    from .official_intel import _search_by_keyword  # 复用同一套 WBI 签名与错误语义

    try:
        rows = _search_by_keyword(query, limit * 4, timeout)
    except (BilibiliError, OSError, ValueError) as exc:
        raise IntelSourceError(f"B站社区情报不可用: {exc.__class__.__name__}") from exc

    tokens = _tokens(keyword)
    ranked: list[IntelHit] = []
    for r in rows:
        uid = r.get("mid") or r.get("author_mid") or 0
        if _is_official_uid(uid):
            continue  # 官号内容归官方层，不在第三方层重复
        title = _strip_em(str(r.get("title") or ""))
        desc = str(r.get("description") or "")
        blob = f"{title} {desc}".casefold()
        if not any(t in blob for t in MAIMAI_TOKENS):
            continue
        # 情报向词只看标题：简介里「每日更新」「最新版本」是 UP 主的固定话术，
        # 拿它当准入条件会把谱面手元、实况也收进来。
        if not any(t in title.casefold() for t in INTEL_TOKENS):
            continue
        bvid = str(r.get("bvid") or "")
        url = f"https://www.bilibili.com/video/{bvid}" if bvid else str(r.get("arcurl") or "")
        if not url:
            continue
        snippet = _strip_em(desc)[:160] or f"{r.get('author') or 'B站 UP'} 的视频简介为空"
        matched = _hit_tokens(tokens, title, snippet)
        hit = IntelHit(
            title=title[:120],
            url=url,
            snippet=snippet,
            tier=TIER_THIRD_PARTY,
            source=f"B站 UP：{r.get('author') or '未知'}",
            site="bilibili.com",
            pubdate=_fmt_date(r.get("pubdate") or r.get("created") or r.get("senddate")),
            account=str(r.get("author") or ""),
            uid=int(uid or 0),
            via="bilibili-search",
            matched=matched,
        )
        ranked.append(hit)

    # 关键词命中的排前面，同组按发布日期倒序（情报类里「新」比「像」更重要）
    ranked.sort(key=lambda h: h.pubdate or "", reverse=True)
    ranked.sort(key=lambda h: 0 if h.matched else 1)
    hits = ranked[:limit]
    _COMMUNITY_CACHE[query] = (time.time(), list(hits))
    return hits


def wiki_background(wiki_sources: dict[str, dict[str, Any]] | None) -> list[dict[str, str]]:
    """百科快照的出处清单（不是情报条目，只说明「背景可以查哪里」）。"""
    out: list[dict[str, str]] = []
    for name, meta in (wiki_sources or {}).items():
        url = str(meta.get("captured_url") or meta.get("requested_url") or "")
        if not url:
            continue
        out.append(
            {
                "file": str(name),
                "title": str(meta.get("title") or name),
                "url": url,
                "license": str(meta.get("license") or ""),
                "captured_at": str(meta.get("fetched_at") or ""),
            }
        )
    return out


def collect(
    query: str,
    limit: int = 5,
    *,
    mock: bool = False,
    third_party: bool = True,
    wiki_sources: dict[str, dict[str, Any]] | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """跑全部启用的情报源，返回 `{hits, sources, background}`；单源失败不影响其它源。

    `third_party=False` 时只跑官方层，`sources` 里也不出现第三方条目——
    这样「关掉第三方」和「第三方全挂了」在返回里能区分开。
    """
    limit = max(1, min(int(limit), 10))
    official: list[IntelHit] = []
    third: list[IntelHit] = []
    states: list[SourceState] = []

    # ---- 官方层：B 站两个官号 ----
    try:
        items = search_official(query, limit=limit, mock=mock, timeout=timeout)
        tokens = _tokens(query)
        for it in items:
            official.append(
                IntelHit(
                    title=it.title,
                    url=it.url,
                    snippet=it.snippet,
                    tier=TIER_OFFICIAL,
                    source=f"{it.account}（B站官号）",
                    site="bilibili.com",
                    pubdate=it.pubdate,
                    account=it.account,
                    uid=it.uid,
                    via=f"bilibili-{it.source}",
                    matched=_hit_tokens(tokens, it.title),
                )
            )
        states.append(
            SourceState("bilibili_official", TIER_OFFICIAL, "B站官号（国服/日服）", True, len(items))
        )
    except (OfficialIntelError, OSError, ValueError):
        states.append(
            SourceState(
                "bilibili_official", TIER_OFFICIAL, "B站官号（国服/日服）", False,
                note="不可用（网络或风控）",
            )
        )

    # ---- 官方层：maimai 官方情报站 ----
    try:
        site_items = search_official_site(query, limit=limit, mock=mock, timeout=timeout)
        official.extend(site_items)
        states.append(
            SourceState("official_site", TIER_OFFICIAL, "maimai 官方情报站", True, len(site_items))
        )
    except (IntelSourceError, OSError, ValueError):
        states.append(
            SourceState("official_site", TIER_OFFICIAL, "maimai 官方情报站", False,
                        note="不可用（结构变化或网络）")
        )

    # ---- 第三方层：B 站资讯 UP + 百科快照 ----
    background: list[dict[str, str]] = []
    if third_party:
        try:
            community = search_community(query, limit=min(limit, 3), mock=mock, timeout=timeout)
            third.extend(community)
            states.append(
                SourceState(
                    "bilibili_community", TIER_THIRD_PARTY, "B站资讯 UP（非官号）",
                    True, len(community),
                    note="二手转述，引用要标「第三方，未核实」",
                )
            )
        except (IntelSourceError, OSError, ValueError):
            states.append(
                SourceState("bilibili_community", TIER_THIRD_PARTY, "B站资讯 UP（非官号）", False,
                            note="不可用（网络或风控）")
            )
        background = wiki_background(wiki_sources)
        states.append(
            SourceState(
                "wiki_snapshot", TIER_THIRD_PARTY, "百科快照（背景）", bool(background),
                len(background),
                note="只作背景，带抓取日期；时效问题仍以官方层为准",
            )
        )

    # 两层各自截断再合并：官方层最多 `limit` 条，第三方层最多 3 条。
    # 不能先合并再截断——官方站一次能给满 10 条，第三方会被整层挤掉。
    official.sort(key=lambda h: h.pubdate or "", reverse=True)
    third.sort(key=lambda h: h.pubdate or "", reverse=True)
    hits = official[:limit] + third[: min(limit, 3)]
    return {
        "hits": hits,
        "sources": [s.as_dict() for s in states],
        "background": background,
    }


def source_lines() -> list[dict[str, Any]]:
    """给文档与检查脚本用的源清单；纯数据，不发请求。"""
    return [
        {"id": "bilibili_official", "tier": TIER_OFFICIAL, "name": "B站官号（国服/日服）",
         "url": ", ".join(f"https://space.bilibili.com/{uid}" for uid in OFFICIAL_ACCOUNTS)},
        {"id": "official_site", "tier": TIER_OFFICIAL, "name": "maimai 官方情报站",
         "url": OFFICIAL_SITE + "/"},
        {"id": "bilibili_community", "tier": TIER_THIRD_PARTY, "name": "B站资讯 UP（非官号）",
         "url": "https://search.bilibili.com/all?keyword=" + urllib.parse.quote("舞萌DX 情报")},
        {"id": "wiki_snapshot", "tier": TIER_THIRD_PARTY, "name": "百科快照（背景）",
         "url": "data/wiki/SOURCES.json"},
    ]
