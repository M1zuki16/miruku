"""水鱼查分器适配器（只查本人，只读）。

- `fetch_b50(qq)`：公开端点，返回 rating 与一部分谱面——接口本身只给这么多，不是全部；
- `fetch_records(token)`：Import-Token 拉全量成绩，用于 B50 端到端校验。

保证：只发读请求、不重试；失败直接抛异常，由调用方决定怎么提示。
不负责：不缓存、不脱敏、不判「这份成绩是不是本人的」——那是 store 与 session 的事。
`MOCK=1` 时返回内置夹具，不发请求。
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from typing import Any

B50_API = "https://www.diving-fish.com/api/maimaidxprober/query/player"
RECORDS_API = "https://www.diving-fish.com/api/maimaidxprober/player/records"
UA = "miruku/1.0 (+personal assistant)"


@dataclass(frozen=True)
class B50Snapshot:
    nickname: str
    rating: int
    charts: list[dict[str, Any]]


def _post(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None, timeout: float = 40) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": UA, **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_b50(qq: str, *, mock: bool = False) -> B50Snapshot:
    if mock:
        return B50Snapshot(
            nickname="（mock）",
            rating=14682,
            charts=[
                {"title": "バカ通信", "ds": 13.6, "achievements": 100.6, "fc": "fc", "ra": 306, "type": "DX"},
                {"title": "Ref:rain (for 7th Heaven)", "ds": 14.0, "achievements": 100.2183, "fc": "fc", "ra": 303, "type": "DX"},
            ],
        )
    data = _post(B50_API, {"qq": qq})
    charts = data.get("charts", {})
    flat: list[dict[str, Any]] = []
    if isinstance(charts, dict):
        for group in charts.values():
            flat.extend(group or [])
    return B50Snapshot(nickname=data.get("nickname", ""), rating=int(data.get("rating", 0)), charts=flat)


def fetch_records(token: str, *, mock: bool = False, timeout: float = 60) -> list[dict[str, Any]]:
    """Import-Token 拉本人全量成绩。

    这是敏感调用（token 等于查分器上的本人权限），只在用户显式要求同步时用；
    `timeout` 给到 60 s，因为全量返回比 b50 大一个量级。
    """
    if mock:
        return [
            {"song_id": 11716, "level_index": 3, "type": "DX", "achievements": 100.6, "fc": "fc", "ds": 13.6, "ra": 306},
            {"song_id": 11821, "level_index": 3, "type": "DX", "achievements": 100.2183, "fc": "fc", "ds": 14.0, "ra": 303},
        ]
    data = _post(RECORDS_API, {}, headers={"Import-Token": token}, timeout=timeout)
    return list(data.get("records", []) if isinstance(data, dict) else data)
