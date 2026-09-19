"""只读查询：把 SQLite 行映射回领域模型。

保证：对外语义只在这一处定义 —— 收录与下架、宴谱、难度排序、同名曲全返回。
agent 层不自己拼 SQL，所以这几种状态只有一处可能写错。本模块全程只读，不 commit，
事务归调用方管。

不负责：不算分（`miruku/domain/`）；不做定数优先级 —— 列里的 `jp_baseline_level` 是
dxdata 基线（等于日服），国服值要经 `df_merge` 投影，`docs/conventions.md §4.1`
规定数字只有一个来源。
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..domain.alias import AliasIndex, Candidate, match
from ..domain.models import AliasEntry, Sheet, Song, VersionInfo

DIFFICULTY_CN = {
    "basic": "BASIC",
    "advanced": "ADVANCED",
    "expert": "EXPERT",
    "master": "MASTER",
    "remaster": "Re:MASTER",
}
DIFFICULTY_COLOR = {
    "basic": "绿谱",
    "advanced": "黄谱",
    "expert": "红谱",
    "master": "紫谱",
    "remaster": "白谱",
}


def _sheet(row: sqlite3.Row) -> Sheet:
    server_ids = tuple(s for s in (row["server_ids"] or "").split(";") if s)
    # 物量缺失必须是 None，不能折成 0：0 会被模型/前端当成「0 个 note」的真数据
    note_count = row["note_count"]
    return Sheet(
        id=row["id"],
        song_id=row["song_id"],
        title=row["title"] if "title" in row.keys() else "",  # noqa: SIM118  # Row 无 __contains__，in row 按值匹配
        type=row["type"],
        difficulty=row["difficulty"],
        level=row["level"] or "",
        # 列已改名，值仍是日服基线。定数为 NULL 时落成 0.0：0 不是合法定数，
        # 所以上层看到 0.0 应当理解为「数据缺失」，而不是一张 0 定数的谱面。
        internal_level=float(row["jp_baseline_level"] or 0),
        note_count=int(note_count) if note_count is not None else None,
        version=row["version"] or "",
        release_date=row["release_date"] or "",
        server_ids=server_ids,
        is_special=bool(row["is_special"]),
        note_designer=row["note_designer"] or "-",
    )


_SHEET_SELECT = """
SELECT sh.*, s.title AS title
FROM sheets sh JOIN songs s ON s.id = sh.song_id
"""


def versions(conn: sqlite3.Connection) -> list[VersionInfo]:
    """全部版本，原样返回、不排序。

    取「当前版本」的逻辑在 `domain/b50.current_version`，这里只负责把行读出来，
    所以不要把排序规则再加一遍。
    """
    rows = conn.execute("SELECT version, abbr, release_date FROM versions").fetchall()
    return [VersionInfo(r["version"], r["abbr"], r["release_date"]) for r in rows]


def current_version(conn: sqlite3.Connection) -> str:
    """当前版本名；判定规则见 `domain/b50.current_version`（同日多版本会抛错）。

    这里不吞异常：版本表不唯一时应该显式失败，而不是让上层拿到一个随手挑的版本。
    """
    from ..domain.b50 import current_version as pick

    return pick(versions(conn))


#: 难度排序：游戏内的档位顺序。用固定的 `DIFF_ORDER` 而不是字符串排序 ——
#: 字典序会把 `advanced` 排到 `basic` 前面，前端列表顺序就乱了。
DIFF_ORDER = {name: i for i, name in enumerate(
    ["basic", "advanced", "expert", "master", "remaster"]
)}


def _diff_rank(difficulty: str) -> int:
    """特殊难度（宴/BUDDY 的 【協】 等）不在标准 5 档里，给兜底序号，避免 index() 抛异常。

    50 足够大，特殊难度一律排在白谱之后，不会挤进标准档位之间。
    """
    return DIFF_ORDER.get(difficulty, 50)


def get_songs(conn: sqlite3.Connection, title: str) -> list[Song]:
    """同名曲可能有多首（Link / [協]青春…），全部返回。

    谱面按 `(type, 难度顺序)` 排序，输出顺序稳定；别名按表里的原序。
    调用方要自己决定同名时取哪首 —— `get_song` 取第一首，那是一个约定，不是「最匹配」。
    """
    rows = conn.execute("SELECT * FROM songs WHERE title = ?", (title,)).fetchall()
    out: list[Song] = []
    for row in rows:
        sheets = [_sheet(r) for r in conn.execute(_SHEET_SELECT + " WHERE sh.song_id = ?", (row["id"],))]
        aliases = [r["name"] for r in conn.execute("SELECT name FROM aliases WHERE song_id = ?", (row["id"],))]
        out.append(
            Song(
                id=row["id"], title=row["title"], artist=row["artist"] or "", version=row["debut_version"] or "",
                category=row["category"] or "", bpm=float(row["bpm"] or 0), aliases=tuple(aliases),
                sheets=tuple(sorted(sheets, key=lambda s: (s.type, _diff_rank(s.difficulty)))),
            )
        )
    return out


def get_song(conn: sqlite3.Connection, title: str) -> Song | None:
    """第一首同名曲；同名时想区分请用 `get_songs`。没有这首曲返回 None。"""
    found = get_songs(conn, title)
    return found[0] if found else None


def load_alias_entries(conn: sqlite3.Connection) -> list[AliasEntry]:
    """一次性载入「歌曲 + 别名」表，供匹配器复用（避免每次查询都 GROUP_CONCAT）。

    分隔符用 `chr(1)` 这个控制字符：曲名里不会出现，避免用逗号切分时被曲名自带的逗号
    切碎。空别名在切分后过滤掉，`LEFT JOIN` 出来的空串不会变成一条别名。
    """
    sep = chr(1)
    rows = conn.execute(
        "SELECT s.id, s.title, GROUP_CONCAT(a.name, ?) AS names FROM songs s "
        "LEFT JOIN aliases a ON a.song_id = s.id GROUP BY s.id",
        (sep,),
    ).fetchall()
    return [
        AliasEntry(r["id"], r["title"], tuple(x for x in (r["names"] or "").split(sep) if x))
        for r in rows
    ]


def find_songs(
    conn: sqlite3.Connection,
    keyword: str,
    limit: int = 5,
    index: AliasIndex | None = None,
) -> list[Candidate]:
    """别名/曲名模糊查找。

    `index` 传入缓存好的 AliasIndex（ToolContext 会缓存），热路径下省掉每次重建。
    不传就现建一个 —— 全表 1800 首建索引要几十毫秒，只适合一次性查询。
    """
    if index is not None:
        return index.match(keyword, limit=limit)
    return match(keyword, load_alias_entries(conn), limit=limit)


def sheets_of(conn: sqlite3.Connection, title: str) -> list[Sheet]:
    """某首曲（第一首同名曲）的全部谱面；曲不存在时返回空列表。"""
    song = get_song(conn, title)
    return list(song.sheets) if song else []


def cn_version(conn: sqlite3.Connection, song_id: str) -> str | None:
    """该曲在国服曲库里的版本名；`cn_songs` 里没有这条时返回 None。"""
    row = conn.execute("SELECT cn_version FROM cn_songs WHERE song_id = ?", (song_id,)).fetchone()
    return row["cn_version"] if row else None


def cn_versions(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """按国服版本分组的曲目数，版本名降序（字符串序，版本名本身按时间命名）。"""
    rows = conn.execute(
        "SELECT cn_version, COUNT(*) c FROM cn_songs GROUP BY cn_version ORDER BY cn_version DESC"
    ).fetchall()
    return [(r["cn_version"], r["c"]) for r in rows]


def sheets_at_effective_level(
    conn: sqlite3.Connection, level: float, *, server: str = "cn", include_special: bool = False
) -> list[Sheet]:
    """按**某服有效定数**反查（`COALESCE(override, baseline)`）。

    与 `sheets_at_level` 的差别：后者只看 dxdata 基线（等于日服），本函数把
    `sheet_server_override` 里该服的调整算进去。国服用 `server='cn'`。
    `=` 是精确比较，浮点定数（14.6 这类）能直接命中，因为值在库里存的也是浮点。
    """
    sql = (
        "SELECT sh.*, s.title AS title"
        " FROM sheets sh JOIN songs s ON s.id = sh.song_id"
        " LEFT JOIN sheet_server_override o ON o.sheet_id = sh.id AND o.server = ?"
        " WHERE COALESCE(o.internal_level, sh.jp_baseline_level) = ?"
    )
    params: list[Any] = [server, level]
    if not include_special:
        sql += " AND sh.is_special = 0"
    sql += " ORDER BY sh.type, sh.difficulty"
    return [_sheet(r) for r in conn.execute(sql, params)]


def sheets_by_ids(conn: sqlite3.Connection, ids: list[str]) -> list[Sheet]:
    """按 id 批量取谱面（用于内存索引算完档位后一次取回，避免 N 次查询）。

    按 500 一批：SQLite 的 `SQLITE_MAX_VARIABLE_NUMBER` 默认 999，留一半余量。
    返回顺序不保证与 `ids` 一致 —— 如果需要对应关系请自己建 map。
    """
    if not ids:
        return []
    out: list[Sheet] = []
    for start in range(0, len(ids), 500):        # 规避 SQLite 变量数上限
        chunk = ids[start:start + 500]
        sql = _SHEET_SELECT + " WHERE sh.id IN (" + ",".join("?" * len(chunk)) + ")"
        out.extend(_sheet(r) for r in conn.execute(sql, chunk))
    return out


def sheets_at_level(conn: sqlite3.Connection, level: float, *, include_special: bool = False) -> list[Sheet]:
    """定数反查。默认排除宴谱；只看 dxdata 基线（日服），分服差异见 `sheets_at_effective_level`。"""
    sql = _SHEET_SELECT + " WHERE sh.jp_baseline_level = ?"
    if not include_special:
        sql += " AND sh.is_special = 0"
    sql += " ORDER BY sh.type, sh.difficulty"
    return [_sheet(r) for r in conn.execute(sql, (level,))]


def level_distribution(conn: sqlite3.Connection, *, include_special: bool = False) -> list[tuple[float, int]]:
    """全库定数分布：`(定数, 张数)`，定数降序。

    默认走 `v_standard_sheets` 视图，它同时排除了宴谱和非标准难度 ——
    只加 `AND is_special = 0` 会漏掉「难度是 【協】 的宴谱」，统计就对不上了。
    """
    # 标准谱面直接走视图，宴谱只有显式 include_special 时才进统计
    if include_special:
        sql = "SELECT jp_baseline_level AS lv, COUNT(*) c FROM sheets"
    else:
        sql = "SELECT jp_baseline_level AS lv, COUNT(*) c FROM v_standard_sheets"
    sql += " GROUP BY jp_baseline_level ORDER BY jp_baseline_level DESC"
    return [(float(r["lv"]), int(r["c"])) for r in conn.execute(sql)]


def songs_by_tag(conn: sqlite3.Connection, tag_id: str, limit: int = 20) -> list[Sheet]:
    """某标签下的谱面，最多 `limit` 张。

    没有 `ORDER BY`，所以截断到哪几张由库自己决定。只当候选集用，
    别把它的顺序当成「热门程度」。
    """
    rows = conn.execute(
        _SHEET_SELECT + " JOIN tag_sheets t ON t.sheet_id = sh.id WHERE t.tag_id = ? LIMIT ?",
        (tag_id, limit),
    )
    return [_sheet(r) for r in rows]


def song_count(conn: sqlite3.Connection) -> int:
    """曲目总数（不是谱面数）。"""
    return conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
