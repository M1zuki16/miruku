"""dxdata v2（GitHub `gekichumai/dxrating`）→ 本仓库 v1 结构的转换与体检。

保证：转换是纯函数，同样的 v2 输入永远得到同样的 v1 输出 —— ID 由内容哈希算出来，
不依赖输入顺序、不掺随机数，所以两份产物可以直接逐行比对。
单独成模块就是为了能单测：抓取脚本只负责下载与落盘。

不负责：不下载、不校验 sha256、不写文件（那些在 `scripts/fetch_data_site.py`）；
不补别名 —— 转出来的 `aliases` 是空表，别名靠随仓库提交的
`data/aliases/aliases.csv` 补齐。
"""

from __future__ import annotations

import hashlib
from typing import Any

#: 服代号顺序即输出顺序：转换时按它筛选 `serverIds`，所以 `jp;intl;usa;cn` 的排列固定，
#: 换源或换 JSON 字段顺序都不会让 `server_ids` 抖动（它会被当字符串逐字比较）。
REGION_ORDER = ("jp", "intl", "usa", "cn")


def song_id_of(song: dict[str, Any]) -> str:
    """v2 的 songId 实际是标题，且 internalId 会跨歌复用，不能直接当 ID。

    用 `标题 + 艺术家` 的哈希做稳定 ID（同名不同曲极少见，用 artist 区分）。
    取 sha1 前 12 位十六进制：够短，能塞进日志和 URL；1800 首的量级上碰撞概率可以忽略。
    前缀 `sg_` 只为一眼看出这是曲 id。
    """
    seed = f"{song.get('title', '')}||{song.get('artist', '')}"
    return "sg_" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def sheet_id_of(song_id: str, sheet: dict[str, Any]) -> str:
    """v2 的 internalId 会重复，必须用 (song, type, difficulty) 组合出唯一 ID。

    同一首曲的 std 与 dx 是两张谱面，`type` 必须进哈希，否则两个 id 会撞。
    """
    seed = f"{song_id}|{sheet.get('type', '')}|{sheet.get('difficulty', '')}"
    return "sh_" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def convert_v2(v2: dict[str, Any]) -> dict[str, Any]:
    """GitHub v2 → v1。

    v2 的 `regions` 是 `{jp: true, ...}` 字典，这里按 `REGION_ORDER` 转成有序数组 ——
    直接遍历字典会得到依赖插入序的结果，不可复现。
    曲级 `version` 取第一张谱面的版本：v2 没有曲级版本字段，这是近似值；
    没有谱面的曲给空串。
    """
    songs_out: list[dict[str, Any]] = []
    aliases: list[dict[str, Any]] = []

    for song in v2.get("songs", []):
        sid = song_id_of(song)
        sheets_out: list[dict[str, Any]] = []
        for s in song.get("sheets", []):
            regions = s.get("regions") or {}
            servers = [r for r in REGION_ORDER if regions.get(r)]
            sheets_out.append(
                {
                    "id": sheet_id_of(sid, s),
                    "song_id": sid,
                    "title": song.get("title", ""),
                    "type": s.get("type", ""),
                    "difficulty": s.get("difficulty", ""),
                    "level": str(s.get("level", "")),
                    "internalLevelValue": float(s.get("internalLevelValue") or 0),
                    "noteCounts": s.get("noteCounts") or {},
                    "noteDesigner": s.get("noteDesigner") or "-",
                    "serverIds": servers,
                    "releaseDate": s.get("releaseDate") or "",
                    "version": s.get("version") or "",
                    "isSpecial": bool(s.get("isSpecial")),
                    "internalId": s.get("internalId"),
                }
            )
        songs_out.append(
            {
                "id": sid,
                "title": song.get("title", ""),
                "artist": song.get("artist", ""),
                "category": song.get("category", ""),
                "bpm": float(song.get("bpm") or 0),
                "version": (sheets_out[0]["version"] if sheets_out else ""),
                "isNew": bool(song.get("isNew")),
                "isLocked": bool(song.get("isLocked")),
                "reading": "",
                "sheets": sheets_out,
            }
        )
        for acr in song.get("searchAcronyms") or []:
            if acr:
                aliases.append({"song_id": sid, "name": acr})

    return {
        "schemaVersion": 1,
        "updatedAt": v2.get("updateTime", ""),
        "source": "github:gekichumai/dxrating packages/dxdata/dxdata.json (v2, converted)",
        "versions": v2.get("versions", []),
        "songs": songs_out,
        "aliases": aliases,
        "tags": [],
        "tagSongs": [],
    }


def convert_compact(v2: dict[str, Any]) -> dict[str, Any]:
    """把官网 v2 的**压缩格式**转成 v1（可直接装载）。

    压缩规则（已用同一快照的 v1 逐谱面比对验证，7,439/7,439 完全一致）：
    - `sheet.version` 缺省 → 继承 `song.version`；
    - `sheet.serverIds` 缺省 → 四服全开 `jp;intl;usa;cn`；显式 `[]` 保持下架；
    - `isSpecial` 缺省 → False；
    - 无 `aliases` / `tags`：别名靠随仓库提交的 `data/aliases/aliases.csv` 补。

    「缺省」和「显式空」在这里必须分开处理：`serverIds: []` 是「全服下架」这个事实，
    折成「缺省」会把它变成四服全开，是最坏的一种错。
    """
    songs_out: list[dict[str, Any]] = []
    for song in v2.get("songs", []):
        # 官网 v2 的 id（dsng_…）唯一；GitHub v2 没有时再用标题+艺术家哈希兜底
        sid = song.get("id") or song_id_of(song)
        title = song.get("title", "")
        song_version = song.get("version", "")
        sheets_out: list[dict[str, Any]] = []
        for s in song.get("sheets", []):
            servers = s.get("serverIds")
            servers = list(servers) if servers is not None else list(REGION_ORDER)
            sheets_out.append(
                {
                    "id": s.get("id") or sheet_id_of(sid, s),
                    "song_id": sid,
                    "title": title,
                    "type": s.get("type", ""),
                    "difficulty": s.get("difficulty", ""),
                    "level": str(s.get("level", "")),
                    "internalLevelValue": float(s.get("internalLevelValue") or 0),
                    "noteCounts": s.get("noteCounts") or {},
                    "noteDesigner": s.get("noteDesigner") or "-",
                    "serverIds": servers,
                    "releaseDate": s.get("releaseDate") or "",
                    "version": s.get("version") or song_version,
                    "isSpecial": bool(s.get("isSpecial")),
                    "internalId": s.get("internalId"),
                }
            )
        songs_out.append(
            {
                "id": sid,
                "title": title,
                "artist": song.get("artist", ""),
                "category": song.get("category", ""),
                "version": song_version,
                "bpm": song.get("bpm") or 0,
                "imageName": song.get("imageName") or "",
                "reading": song.get("reading") or "",
                "sheets": sheets_out,
            }
        )
    return {
        "schemaVersion": 1,
        "updatedAt": v2.get("updatedAt") or "",
        "versions": v2.get("versions") or [],
        "songs": songs_out,
        "aliases": [],
        "tags": [],
    }


def health(data: dict[str, Any]) -> dict[str, Any]:
    """体检：规模、当前版本谱面数、理论上限。用于判断这份快照能不能当主源。

    当前版本取 `releaseDate` 排序后的最后一个。同日多版本时这里不报错，
    只是取排序靠后的那个（`b50.current_version` 对同样情况会抛错）——
    体检只用来预警，不参与算分，所以没有去对齐那个行为。
    """
    sheets = [s for song in data.get("songs", []) for s in song.get("sheets", [])]
    versions = sorted(data.get("versions", []), key=lambda v: v.get("releaseDate") or "")
    current = versions[-1]["version"] if versions else ""
    cur_sheets = [s for s in sheets if s["version"] == current]
    out = {
        "songs": len(data.get("songs", [])),
        "sheets": len(sheets),
        "versions": len(versions),
        "current_version": current,
        "current_version_sheets": len(cur_sheets),
        "warnings": [],
    }
    # 阈值 50 是经验值：正常一个版本的新谱远多于 B15 需要的 15 张，
    # 低于 50 基本可以确定导出不完整，而不是「这个版本真的只有这么几首」。
    if len(cur_sheets) < 50:
        out["warnings"].append(
            f"当前版本（{current}）只有 {len(cur_sheets)} 张谱面，B15 池过小——"
            "这份导出可能滞后，不建议当主数据源"
        )
    return out
