"""BEMANICN 街机地图适配器（`https://map.bemanicn.com`）。

用途：机厅情报——哪些店有舞萌、几台、什么版本、币价、地址、营业时间。
它与「版本 / 活动情报只查两个 B 站官号」互不替代，分工是固定的：

| 情报类型 | 数据源 |
|---|---|
| 版本更新 / 新曲 / 活动 / 赛事 | 两个 B 站官号（`official_intel.py`） |
| 机厅 / 店铺 / 机台 | 本模块（BEMANICN 街机地图） |

取数方式：
- 站点是 Laravel + Inertia，店铺页 `/s/{id}` 带 `X-Inertia` 与 `X-Inertia-Partial-Data: shop`
  就直接拿 JSON（约 7 KB/店，整页约 150 KB）；
- 全站在 `sitemap.xml` 里给出约 3,850 个店铺 URL，由 `scripts/arcade_sync.py` 抓成本地索引
  `data/arcade/arcades.json`（可断点续抓）；查询只读本地，不实时打站点；
- 索引缺失或为空时，工具返回 `available: false` 并提示先同步：查不到就说没有，不臆造店名地址。
"""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
BASE = "https://map.bemanicn.com"
SHOP_URL = BASE + "/s/{id}"
CITY_JSON = BASE + "/json/city"
COUNTY_JSON = BASE + "/json/county"

#: maimai DX 的 title_id（站点内部编号）；其余为 CHUNITHM=3、太鼓=31、jubeat=34…
MAIMAI_TITLE_ID = 1

#: 店铺状态：1 营业中，0 已关闭（站点语义，非本项目的约定）
STATUS_OPEN = 1


class BemanicnError(RuntimeError):
    """拿不到店铺数据：网络失败，或 `shop` 字段结构变了。"""


@dataclass(frozen=True)
class Arcade:
    """店内某款机台的配置。"""

    title_id: int
    quantity: int
    version: str = ""
    coin: int = 0
    eacoin: int = 0
    comment: str = ""

    @property
    def is_maimai(self) -> bool:
        return int(self.title_id) == MAIMAI_TITLE_ID


@dataclass(frozen=True)
class Shop:
    """一家机厅。"""

    id: int
    name: str
    address: str = ""
    city_code: str = ""
    county_code: str = ""
    city: str = ""
    county: str = ""
    status: int = STATUS_OPEN
    start_time: int = 0
    end_time: int = 0
    price: Any = None
    transport: str = ""
    arcades: tuple[Arcade, ...] = field(default_factory=tuple)

    @property
    def maimai(self) -> tuple[Arcade, ...]:
        return tuple(a for a in self.arcades if a.is_maimai)

    @property
    def maimai_count(self) -> int:
        return sum(int(a.quantity or 0) for a in self.maimai)

    @property
    def url(self) -> str:
        return SHOP_URL.format(id=self.id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "address": self.address,
            "city_code": self.city_code,
            "county_code": self.county_code,
            "city": self.city,
            "county": self.county,
            "status": self.status,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "price": self.price,
            "transport": self.transport,
            "url": self.url,
            "maimai_count": self.maimai_count,
            "arcades": [
                {
                    "title_id": a.title_id,
                    "quantity": a.quantity,
                    "version": a.version,
                    "coin": a.coin,
                    "eacoin": a.eacoin,
                }
                for a in self.arcades
            ],
        }


def _get_json(url: str, *, partial: str | None = None, timeout: float = 20.0) -> Any:
    headers = {
        "User-Agent": UA,
        "Accept": "application/json",
        "Referer": BASE,
        "X-Requested-With": "XMLHttpRequest",
    }
    if partial:
        headers["X-Inertia"] = "true"
        headers["X-Inertia-Partial-Component"] = "Shop/Show"
        headers["X-Inertia-Partial-Data"] = partial
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_shop(payload: dict[str, Any], *, city: str = "", county: str = "") -> Shop:
    """把 Inertia 的 `shop` 字典解析成 `Shop`；单个机台字段坏了就跳过那一台，不让整家店失败。"""
    if not isinstance(payload, dict) or "id" not in payload:
        raise BemanicnError("shop 字段结构异常")
    arcades: list[Arcade] = []
    for a in payload.get("arcades") or []:
        if not isinstance(a, dict):
            continue
        try:
            arcades.append(
                Arcade(
                    title_id=int(a.get("title_id") or 0),
                    quantity=int(a.get("quantity") or 0),
                    version=str(a.get("version") or ""),
                    coin=int(a.get("coin") or 0),
                    eacoin=int(a.get("eacoin") or 0),
                    comment=str(a.get("comment") or ""),
                )
            )
        except (TypeError, ValueError):
            continue
    return Shop(
        id=int(payload.get("id") or 0),
        name=str(payload.get("name") or ""),
        address=str(payload.get("address") or ""),
        city_code=str(payload.get("city_code") or ""),
        county_code=str(payload.get("county_code") or ""),
        city=city,
        county=county,
        status=int(payload.get("status") or 0),
        start_time=int(payload.get("start_time") or 0),
        end_time=int(payload.get("end_time") or 0),
        price=payload.get("price"),
        transport=str(payload.get("transport") or ""),
        arcades=tuple(arcades),
    )


def fetch_shop(shop_id: int, *, timeout: float = 20.0) -> Shop:
    """实时拉一家店，只取 `shop` 字段（约 7 KB）。"""
    data = _get_json(SHOP_URL.format(id=int(shop_id)), partial="shop", timeout=timeout)
    props = (data or {}).get("props") or {}
    return parse_shop(props.get("shop") or {})


def load_city_names(*, timeout: float = 20.0) -> dict[str, str]:
    """站点自带城市字典（code → 名称），用于索引补名。"""
    rows = _get_json(CITY_JSON, timeout=timeout)
    return {str(r.get("city_code") or ""): str(r.get("name") or "") for r in rows if r.get("city_code")}


def load_county_names(*, timeout: float = 20.0) -> dict[str, str]:
    rows = _get_json(COUNTY_JSON, timeout=timeout)
    return {str(r.get("county_code") or ""): str(r.get("name") or "") for r in rows if r.get("county_code")}


def load_index(path: Path) -> list[dict[str, Any]]:
    """读本地索引（由 `scripts/arcade_sync.py` 生成）；文件缺失或不是合法 JSON 时返回空列表。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    shops = data.get("shops") if isinstance(data, dict) else data
    return [s for s in (shops or []) if isinstance(s, dict)]


def search_index(
    shops: list[dict[str, Any]],
    *,
    city: str = "",
    keyword: str = "",
    only_maimai: bool = True,
    only_open: bool = True,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """在本地索引里按城市与关键词筛选，纯函数，离线可测。"""
    city = (city or "").strip()
    # 城市名归一：先去掉「市/省/区/县」后缀再比，否则「郑州大上海城店」会被「上海」命中
    city_norm = city.rstrip("市省区县") if city else ""
    keyword = (keyword or "").strip().casefold()
    out: list[dict[str, Any]] = []
    for s in shops:
        if only_open and int(s.get("status") or 0) != STATUS_OPEN:
            continue
        if only_maimai and int(s.get("maimai_count") or 0) <= 0:
            continue
        if city_norm:
            region = (s.get("city") or "") + (s.get("county") or "")
            # 索引里没有行政区名时（老数据、手工条目）才退回地址匹配
            if city_norm not in region and (
                region.strip() or city_norm not in (s.get("address") or "")
            ):
                continue
        if keyword:
            blob = " ".join(
                str(s.get(k) or "") for k in ("name", "address", "city", "county", "transport")
            ).casefold()
            if keyword not in blob:
                continue
        out.append(s)
    out.sort(key=lambda x: (-int(x.get("maimai_count") or 0), str(x.get("name") or "")))
    return out[: max(1, int(limit))]


def index_meta(path: Path) -> dict[str, Any]:
    """读索引的 `meta`（抓取时间等）；文件缺失或损坏给空 dict，让调用方自己回落到空串。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("meta") or {} if isinstance(data, dict) else {}


def crawl_shops(
    ids: list[int],
    *,
    city_names: dict[str, str] | None = None,
    county_names: dict[str, str] | None = None,
    delay: float = 0.25,
    timeout: float = 20.0,
    on_shop: Any = None,
) -> list[dict[str, Any]]:
    """按 id 列表逐个抓店铺（同步、带限速），`on_shop` 用于增量落盘。

    单店失败只跳过并继续：几千家店里挂掉几家是常态，整批失败等于这次同步白跑。
    """
    city_names = city_names or {}
    county_names = county_names or {}
    out: list[dict[str, Any]] = []
    for sid in ids:
        try:
            shop = fetch_shop(sid, timeout=timeout)
        except (BemanicnError, OSError, ValueError, json.JSONDecodeError):
            time.sleep(delay)
            continue
        shop = Shop(
            **{
                **shop.__dict__,
                "city": city_names.get(shop.city_code, ""),
                "county": county_names.get(shop.county_code, ""),
            }
        )
        row = shop.to_dict()
        out.append(row)
        if on_shop is not None:
            on_shop(row)
        time.sleep(delay)
    return out
