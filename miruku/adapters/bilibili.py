"""B 站视频检索适配器（WBI 签名 + 由工具层降级）。

- 真实实现：`/x/web-interface/wbi/search/type`，请求参数带 WBI 签名（`w_rid` / `wts`）；
- 失败（风控、网络、号回错误码）抛 `BilibiliError`，工具层据此降级成「给搜索链接」；
- `MOCK=1` 返回固定夹具，不联网。

保证：只发读请求；返回缺 `bvid` 时用 `arcurl`，两者都没有就给空串，不拼一个假链接。
不负责：不判断结果是否与舞萌相关，那是工具层和模型的事。

WBI 算法参考 bilibili-API-collect 的《WBI 签名》。
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
NAV_API = "https://api.bilibili.com/x/web-interface/nav"
SEARCH_API = "https://api.bilibili.com/x/web-interface/wbi/search/type"

#: 官方 WBI 混淆表（64 项定长置换）。抄错一位签名就全错，所以原样保留，不做重排。
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]


class BilibiliError(RuntimeError):
    """B 站检索不可用（风控、超时、接口回错误码、WBI key 拿不到）。"""


@dataclass(frozen=True)
class VideoItem:
    title: str
    author: str
    url: str
    play: int = 0
    duration: str = ""


def mixin_key(img_key: str, sub_key: str) -> str:
    """32 位 mixin key：按混淆表从 `img_key + sub_key` 里取位。key 短于 64 时少取几位，不补。"""
    raw = img_key + sub_key
    return "".join(raw[i] for i in MIXIN_KEY_ENC_TAB if i < len(raw))[:32]


def sign_params(params: dict[str, Any], img_key: str, sub_key: str, *, wts: int | None = None) -> dict[str, str]:
    """补上 `wts` 与 `w_rid`：按 key 排序、URL 编码后拼串，再加 mixin key 取 md5。

    `wts` 可显式传入，只为让签名可复现（测试与排障用）；缺省取当前时间。
    """
    params = {k: str(v) for k, v in params.items()}
    params["wts"] = str(wts if wts is not None else int(time.time()))
    ordered = "&".join(f"{k}={urllib.parse.quote(params[k], safe='')}" for k in sorted(params))
    params["w_rid"] = hashlib.md5((ordered + mixin_key(img_key, sub_key)).encode()).hexdigest()
    return params


def _get_json(url: str, timeout: float = 8.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://www.bilibili.com/"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _wbi_keys(timeout: float = 8.0) -> tuple[str, str]:
    data = _get_json(NAV_API, timeout=timeout)
    wbi = (data.get("data") or {}).get("wbi_img") or {}
    img = (wbi.get("img_url") or "").rsplit("/", 1)[-1].split(".")[0]
    sub = (wbi.get("sub_url") or "").rsplit("/", 1)[-1].split(".")[0]
    if not img or not sub:
        raise BilibiliError("拿不到 WBI key（可能被风控）")
    return img, sub


MOCK_ITEMS = [
    VideoItem("【maimai】系ぎて MASTER AP", "示例UP", "https://www.bilibili.com/video/BV1xx411c7mD", 12000, "3:21"),
    VideoItem("系ぎて 谱面确认（maimai DX）", "示例UP2", "https://www.bilibili.com/video/BV1yy411c7mE", 8000, "1:45"),
]


def search_videos(keyword: str, limit: int = 5, *, mock: bool = False, timeout: float = 8.0) -> list[VideoItem]:
    """按关键词搜 B 站视频；失败抛 `BilibiliError`，由工具层降级成给搜索链接。"""
    if mock:
        return MOCK_ITEMS[:limit]
    img, sub = _wbi_keys(timeout=timeout)
    params = sign_params(
        {"search_type": "video", "keyword": keyword, "page": 1, "page_size": max(1, min(limit, 20))},
        img,
        sub,
    )
    url = SEARCH_API + "?" + urllib.parse.urlencode(params)
    data = _get_json(url, timeout=timeout)
    if data.get("code") != 0:
        raise BilibiliError(f"B站返回错误码 {data.get('code')}: {data.get('message')}")
    results = (data.get("data") or {}).get("result") or []
    items: list[VideoItem] = []
    for r in results[:limit]:
        bvid = r.get("bvid") or ""
        items.append(
            VideoItem(
                title=_strip_em(r.get("title", "")),
                author=r.get("author", ""),
                url=f"https://www.bilibili.com/video/{bvid}" if bvid else (r.get("arcurl") or ""),
                play=int(r.get("play") or 0),
                duration=r.get("duration", ""),
            )
        )
    return items


def _strip_em(text: str) -> str:
    """去掉标题里的 `<em class="keyword">` 高亮标签；B 站会把命中的关键词包起来。"""
    import re

    return re.sub(r"<[^>]+>", "", text or "")


def search_url(keyword: str) -> str:
    """B 站搜索页链接：检索失败时给这个，让用户自己点进去看。"""
    return "https://search.bilibili.com/all?keyword=" + urllib.parse.quote(keyword, safe="")
