"""情报搜索适配器：只查两个 B 站官号。

情报类信息（版本更新 / 新曲 / 活动 / 赛事）的来源只有两个：
- 国服：舞萌DX `UID 481648327`
- 日服：舞萌でらっくす公式 `UID 552507635`

本模块不含任何通用搜索引擎（tavily / exa / serpapi / ddg / baidu / sogou 都已删除）。
B 站搜索接口只当作发现官号内容的入口：结果按 `mid ∈ 官号` 硬过滤，非官号内容不进工具输出。

三条官号内容路径，按可靠性排序：
1. `space/wbi/arc/search`（投稿列表，偶发风控 412 / -352，重试 2 次）；
2. `polymer/web-dynamic/v1/feed/space`（动态，需 cookie，尽力尝试）；
3. B 站搜索「账号名 + 关键词」再按 mid 过滤（搜索接口最稳）。

保证：拿不到任何官号内容就抛 `OfficialIntelError`，工具层据此回「没查到」。
不负责：不降级到别的站点、不摘要、不判断这条情报与问题是否相关（关键词命中只用于排序）。
"""

from __future__ import annotations

import http.cookiejar
import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .bilibili import UA, BilibiliError, _get_json, _strip_em, _wbi_keys, sign_params

#: 唯一允许的情报来源：UID → (账号名, 服)。加账号等于改情报范围，要同步改提示词与文档。
OFFICIAL_ACCOUNTS: dict[int, tuple[str, str]] = {
    481648327: ("舞萌DX", "国服"),
    552507635: ("舞萌でらっくす公式", "日服"),
}

SPACE_API = "https://api.bilibili.com/x/space/wbi/arc/search"
SEARCH_API = "https://api.bilibili.com/x/web-interface/wbi/search/type"
DYNAMIC_API = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"

#: 官号内容缓存：uid → (抓取时间戳, 原始条目)。风控期避免反复打接口，代价是最多旧 5 分钟。
_CACHE: dict[int, tuple[float, list[dict[str, Any]]]] = {}
_CACHE_TTL = 300.0


class OfficialIntelError(RuntimeError):
    """取不到官号情报：网络失败、风控，或两个官号都没有可用内容。"""


@dataclass(frozen=True)
class IntelItem:
    """一条官号情报。"""

    title: str
    url: str
    snippet: str
    uid: int
    account: str
    server: str
    pubdate: str  # YYYY-MM-DD；取不到时间给空串，不填当天日期
    bvid: str = ""
    source: str = "space"  # space | dynamic | search


#: 离线与测试夹具：只含两个官号，国服、日服各一条
MOCK_ITEMS: list[IntelItem] = [
    IntelItem(
        title="【maimai】新曲追加情报（国服）",
        url="https://space.bilibili.com/481648327",
        snippet="国服官号动态：新版本收录曲目一览（夹具数据，非真实）",
        uid=481648327,
        account="舞萌DX",
        server="国服",
        pubdate="2026-12-04",
        bvid="BV1xx411c7mD",
        source="space",
    ),
    IntelItem(
        title="【maimai】新曲追加情報（日服）",
        url="https://space.bilibili.com/552507635",
        snippet="日服官号动态：新曲・イベント情報（夹具数据，非真实）",
        uid=552507635,
        account="舞萌でらっくす公式",
        server="日服",
        pubdate="2026-12-03",
        bvid="BV1yy411c7mE",
        source="space",
    ),
]


def _fmt_date(ts: Any) -> str:
    """把秒级时间戳写成 `YYYY-MM-DD`；任何异常值都返回空串，不猜时间。"""
    try:
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except (TypeError, ValueError, OSError):
        return ""


def _is_official(uid: Any) -> bool:
    try:
        return int(uid) in OFFICIAL_ACCOUNTS
    except (TypeError, ValueError):
        return False


def _keyword_hit(keyword: str, *fields: str) -> bool:
    """任一 token 命中标题或简介即算命中；空关键词视为命中（用来「给我看看最近发了什么」）。"""
    kw = (keyword or "").strip().casefold()
    if not kw:
        return True
    blob = " ".join(f or "" for f in fields).casefold()
    tokens = [t for t in kw.replace("　", " ").split() if t]
    return any(t in blob for t in tokens) if tokens else True


def _space_videos(uid: int, timeout: float) -> list[dict[str, Any]]:
    """拉某个官号最近的投稿（WBI 签名）；风控时抛 `BilibiliError` 或 `HTTPError`。"""
    img, sub = _wbi_keys(timeout=timeout)
    params = {
        "mid": uid,
        "ps": 20,
        "pn": 1,
        "order": "pubdate",
        "platform": "web",
        "web_location": 1550101,
    }
    url = SPACE_API + "?" + urllib.parse.urlencode(sign_params(params, img, sub))
    data = _get_json(url, timeout=timeout)
    if data.get("code") != 0:
        raise BilibiliError(f"space 接口返回 {data.get('code')}: {data.get('message')}")
    vlist = ((data.get("data") or {}).get("list") or {}).get("vlist") or []
    return list(vlist)


def _dynamics(uid: int, timeout: float) -> list[dict[str, Any]]:
    """官号动态（新曲/活动首发常在动态里）。需要 cookie，失败即放弃。"""
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [("User-Agent", UA), ("Referer", "https://www.bilibili.com/")]
    opener.open("https://www.bilibili.com/", timeout=timeout).read()  # 拿 buvid3
    qs = urllib.parse.urlencode(
        {"host_mid": uid, "offset": "", "timezone_offset": -480, "features": "itemOpusStyle"}
    )
    raw = opener.open(DYNAMIC_API + "?" + qs, timeout=timeout).read().decode("utf-8")
    data = json.loads(raw)
    if data.get("code") != 0:
        raise BilibiliError(f"动态接口返回 {data.get('code')}: {data.get('message')}")
    out: list[dict[str, Any]] = []
    for it in ((data.get("data") or {}).get("items") or []):
        modules = it.get("modules") or {}
        dyn = modules.get("module_dynamic") or {}
        major = dyn.get("major") or {}
        opus = major.get("opus") or {}
        text = opus.get("title") or ((dyn.get("desc") or {}).get("text") or "")
        pub = (modules.get("module_author") or {}).get("pub_ts")
        out.append(
            {
                "mid": uid,
                "title": _strip_em(str(text or ""))[:120],
                "description": str((dyn.get("desc") or {}).get("text") or "")[:300],
                "created": pub,
                "bvid": "",
                "dynamic_id": it.get("id_str") or "",
            }
        )
    return out


def _search_by_keyword(keyword: str, limit: int, timeout: float) -> list[dict[str, Any]]:
    """B 站全局搜索，只作发现入口：调用方必须按 mid 过滤，否则会把别人的视频当官号情报。"""
    img, sub = _wbi_keys(timeout=timeout)
    params = sign_params(
        {"search_type": "video", "keyword": keyword, "page": 1, "page_size": max(1, min(limit * 4, 40))},
        img,
        sub,
    )
    url = SEARCH_API + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, timeout=timeout)
    if data.get("code") != 0:
        raise BilibiliError(f"search 接口返回 {data.get('code')}: {data.get('message')}")
    return list((data.get("data") or {}).get("result") or [])


def _discovery_queries(account: str, keyword: str) -> list[str]:
    """账号名变体 + 关键词，去重后返回；搜索只用来发现官号条目。"""
    kw = (keyword or "").strip()
    base = [account]
    if kw:
        base.insert(0, f"{account} {kw}")
    # 带「公式」的日服官号命中率明显更高，所以只给不带「公式」的账号补这两个变体
    base.extend([f"{account} 公式", f"{account} 官方"]) if "公式" not in account else None
    seen: list[str] = []
    for q in base:
        if q and q not in seen:
            seen.append(q)
    return seen


def _rows_for_account(uid: int, account: str, keyword: str, limit: int, timeout: float) -> list[dict[str, Any]]:
    """按可靠性依次试三条路径，返回该官号的原始条目（可能为空，空也返回，不抛）。"""
    cached = _CACHE.get(uid)
    if cached and (time.time() - cached[0]) < _CACHE_TTL:
        return list(cached[1])

    rows: list[dict[str, Any]] = []
    # 1) 投稿接口：风控是间歇性的，隔 0.8 s 再试一次就够，不排指数退避
    for attempt in range(2):
        try:
            rows = _space_videos(uid, timeout)
            break
        except (BilibiliError, OSError, ValueError, json.JSONDecodeError):
            if attempt == 0:
                time.sleep(0.8)
    # 2) 动态接口
    if not rows:
        try:
            rows = _dynamics(uid, timeout)
        except (BilibiliError, OSError, ValueError, json.JSONDecodeError):
            rows = []
    # 3) 搜索发现 + mid 硬过滤：每条查询单独 try，一条查询失败不该让整轮没有结果
    if not rows:
        merged: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for q in _discovery_queries(account, keyword):
            try:
                for r in _search_by_keyword(q, limit, timeout):
                    key = str(r.get("bvid") or r.get("aid") or "")
                    if key and key in seen_ids:
                        continue
                    seen_ids.add(key)
                    merged.append(r)
            except (BilibiliError, OSError, ValueError, json.JSONDecodeError):
                continue
        rows = merged

    if rows:
        _CACHE[uid] = (time.time(), list(rows))
    return rows


def search_official(
    keyword: str = "", limit: int = 5, *, mock: bool = False, timeout: float = 8.0
) -> list[IntelItem]:
    """按关键词查两个官号的情报，只返回官号内容。

    - 关键词命中标题或简介的优先；一个都没命中时返回该官号最近内容，由工具层说明
      「没找到直接相关的」——空结果和「没有内容」是两件事；
    - 两个官号都取不到时抛 `OfficialIntelError`，工具层据此回「没查到」，不换源。
    """
    limit = max(1, min(int(limit), 10))
    if mock:
        return MOCK_ITEMS[:limit]

    collected: list[IntelItem] = []
    errors: list[str] = []
    for uid, (account, server) in OFFICIAL_ACCOUNTS.items():
        rows = _rows_for_account(uid, account, keyword, limit, timeout)
        if not rows:
            errors.append(f"{account}: 不可用")

        hits: list[IntelItem] = []
        for r in rows:
            row_uid = r.get("mid") or r.get("author_mid") or uid
            if not _is_official(row_uid):
                continue  # 非官号一律丢弃：搜索路径的这条约束一松，情报来源就不可控了
            title = _strip_em(r.get("title") or "")
            desc = r.get("description") or ""
            bvid = r.get("bvid") or ""
            dyn_id = r.get("dynamic_id") or ""
            if bvid:
                url = f"https://www.bilibili.com/video/{bvid}"
            elif dyn_id:
                url = f"https://t.bilibili.com/{dyn_id}"
            else:
                url = f"https://space.bilibili.com/{uid}"
            hits.append(
                IntelItem(
                    title=title,
                    url=url,
                    snippet=str(desc)[:160],
                    uid=int(row_uid),
                    account=account,
                    server=server,
                    pubdate=_fmt_date(r.get("created") or r.get("pubdate") or r.get("senddate")),
                    bvid=bvid,
                    source="dynamic" if dyn_id else ("space" if "created" in r and not bvid else "search"),
                )
            )

        if not hits:
            continue
        matched = [h for h in hits if _keyword_hit(keyword, h.title, h.snippet)]
        collected.extend((matched or hits)[: max(1, limit)])

    if not collected:
        detail = "；".join(errors) if errors else "官号暂无可用内容"
        raise OfficialIntelError(detail)

    collected.sort(key=lambda x: x.pubdate, reverse=True)
    return collected[:limit]


def account_lines() -> list[dict[str, Any]]:
    """给工具与文档用的官号清单；纯数据，不发请求。"""
    return [
        {"uid": uid, "account": name, "server": server, "space": f"https://space.bilibili.com/{uid}"}
        for uid, (name, server) in OFFICIAL_ACCOUNTS.items()
    ]
