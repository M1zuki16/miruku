"""水鱼（国服）定数优先层：`df_music.ds` 与 KB 定数的合并、反查与冲突统计。

优先级（仅国服）：

```
水鱼 df_music.ds（国服）  >  KB 国服覆盖 sheet_server_override(server='cn')  >  KB 基线 jp_baseline_level
```

为什么不是直接拿 `sheets.jp_baseline_level` 比：本地基线是**日服**定数，国服调整在
`sheet_server_override` 里。实测（5,554 张可比谱面）：

| 比较对象 | 冲突数 | 占比 |
|---|---:|---:|
| 水鱼 ds vs KB **日服基线** | 632 | 11.38% |
| 水鱼 ds vs KB **国服有效值** | 2 | 0.04% |

所以大多数「数据打架」其实是拿日服基线跟国服水鱼比出来的假冲突。

保证：定数优先级只在 `miruku/domain/` 之外这一层实现一次，所有消费方都读同一个
`LevelResolution`（`docs/conventions.md §4.1`）。水鱼数据缺失时整体降级到 KB 值
（`has_df` 返回 False），不抛错、不返回 None 让调用方崩。

匹配键是 `(曲名, 谱面类型)` —— 两边 song id 体系不同（水鱼官方数字 id vs KB `dsng_xxx`），
按 id 连不上。
**同名曲目（如 `Link`）匹配不唯一时不套用水鱼值**：这类谱面回落各自的 KB 值并标 `ambiguous`，
因为同一个水鱼数值无法同时对应两首同名曲，硬套会改错其中一首。

不负责：不算 Rating（`domain/rating.py`）、不写库、不发网络请求；
水鱼原始数据的抓取与落库在 `store/divingfish.py`。
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

#: 难度顺序。**索引**有外部含义：水鱼 `df_music.ds` / `df_music.levels` 是按这个顺序
#: 排的数组（basic=0 … remaster=4），改顺序等于把每张谱面的定数错位一格。
LEVEL_ORDER = ("basic", "advanced", "expert", "master", "remaster")
# 水鱼 type → KB sheets.type。官方给 DX/SD，部分接口给小写，两种都收。
TYPE_MAP = {"DX": "dx", "SD": "std", "dx": "dx", "sd": "std", "std": "std"}

#: 这几个字符串会原样出现在工具返回的 `level_source` 字段里，改字等于改对外契约。
SOURCE_DF = "水鱼(国服)"
SOURCE_KB_CN = "KB(国服覆盖)"
SOURCE_KB_INTL = "KB(国际服覆盖)"
SOURCE_KB_JP = "KB(日服基线)"
SERVERS = ("cn", "intl", "jp")          # 可查询的服务器；usa 没有覆盖数据，一律等同 jp


def kb_type(df_type: str) -> str:
    """水鱼类型 → KB 类型。`TYPE_MAP` 里没有的原样小写返回，不猜也不丢。"""
    return TYPE_MAP.get(str(df_type), str(df_type).lower())


def _norm(title: str) -> str:
    """曲名归一（仅用于匹配）：合并空白 + casefold，逐字符相等才算同一首。"""
    return " ".join(str(title).split()).casefold()


def _as_float(value: Any) -> float | None:
    """转浮点；None / 空串 / 转不动一律 None。

    不折成 0：0 是「有值但是 0」，与「没有这个值」在合并逻辑里走两条完全不同的路。
    """
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    """表在不在。缺失返回 False —— 干净检出 / CI 没有水鱼表，这是正常状态。"""
    try:
        return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())
    except sqlite3.Error:
        return False

@dataclass(frozen=True)
class KbRow:
    """KB 侧一行：日服基线 + 各服覆盖。

    `jp` 是基线，`cn` / `intl` 是覆盖值，`None` 表示**该服没有覆盖**，
    不是「覆盖成 0」。`has_override` 与 `cn is not None` 等价。
    """

    sheet_id: str
    title: str
    kb_type: str
    difficulty: str
    level: str                 # 基线等级文本
    jp: float | None           # 日服基线定数
    cn: float | None           # 国服覆盖定数（无覆盖时为 None）
    cn_level: str              # 国服覆盖等级文本（无覆盖时为空）
    intl: float | None = None  # 国际服覆盖定数
    intl_level: str = ""
    has_override: bool = False
    is_special: bool = False

    @property
    def effective(self) -> float | None:
        """国服有效定数（覆盖优先）。"""
        return self.cn if self.cn is not None else self.jp

    @property
    def effective_text(self) -> str:
        """有覆盖用覆盖的等级文本，否则基线文本。

        文本与定数同源，所以不会出现「等级 13+ / 定数 14.6」这种自相矛盾的组合。
        """
        return self.cn_level or self.level

    @property
    def source(self) -> str:
        """KB 值的出处。只在没有水鱼值时才用它，会出现在工具返回的 `level_source` 里。"""
        return SOURCE_KB_CN if self.has_override else SOURCE_KB_JP

    def level_for(self, server: str) -> float | None:
        """某服有效定数，**不含**水鱼值 —— 水鱼只在 cn 上叠加，那一步在 `resolve_row` 里做。

        未知 server 一律按 jp 返回：`usa` 没有覆盖数据，与日服同值。
        """
        if server == "cn":
            return self.effective
        if server == "intl":
            return self.intl if self.intl is not None else self.jp
        return self.jp                      # jp / usa：无覆盖数据

    def text_for(self, server: str) -> str:
        """该服的等级文本，与 `level_for` 配对使用。"""
        if server == "cn":
            return self.effective_text
        if server == "intl":
            return self.intl_level or self.level
        return self.level

    def source_for(self, server: str) -> str:
        """该服 KB 值的出处，与 `level_for` 配对使用。"""
        if server == "cn":
            return self.source
        if server == "intl":
            return SOURCE_KB_INTL if self.intl is not None else SOURCE_KB_JP
        return SOURCE_KB_JP


@dataclass(frozen=True)
class LevelResolution:
    """一次定数解析的结果。

    `internal_level` 为 None 只出现在「连 KB 基线都没有」的极端情况；正常降级路径给
    KB 值而不是 None。`kb_*` 字段一律保留原始 KB 值：被覆盖的不等于事实，
    冲突时要能回查。`conflict` 只在「水鱼与国服有效值不一致」时为真；
    `vs_jp_baseline` 是另一回事 —— 日服与国服本来就有差，那不是数据问题。
    """

    internal_level: float | None
    level_text: str | None
    source: str
    server: str = "cn"
    kb_internal_level: float | None = None      # 日服基线
    kb_cn_internal_level: float | None = None   # 国服有效值
    df_internal_level: float | None = None
    levels_by_server: dict[str, float | None] | None = None
    conflict: bool = False                      # 水鱼 vs 国服有效值不一致
    vs_jp_baseline: bool = False                # 水鱼 vs 日服基线不一致（多为正常国服差异）
    delta: float | None = None                  # 水鱼 - 国服有效值
    ambiguous: bool = False                     # 同名曲目匹配不唯一
    intl_level_label: str | None = None         # 国际服只有等级标签、没有配套定数时单独给出

    @property
    def as_dict(self) -> dict[str, Any]:
        """给工具层直接返回的字典。

        只输出有值的字段：缺值就不出现这个键，而不是给 null ——
        否则前端与模型都要区分「没有这个键」和「键是 null」两种同义情况。
        """
        out: dict[str, Any] = {"level_source": self.source, "server": self.server}
        if self.internal_level is not None:
            out["internal_level"] = self.internal_level
        if self.level_text:
            out["level"] = self.level_text
        if self.intl_level_label:
            out["intl_level_label"] = self.intl_level_label
            out["intl_level_label_note"] = "国际服只有等级标签、没有配套定数；定数按日服基线给出"
        if self.levels_by_server:
            out["levels_by_server"] = {k: v for k, v in self.levels_by_server.items() if v is not None}
        if self.kb_internal_level is not None and self.source != SOURCE_KB_JP:
            out["kb_internal_level"] = self.kb_internal_level
        if self.kb_cn_internal_level is not None:
            out["kb_cn_internal_level"] = self.kb_cn_internal_level
        if self.conflict:
            out["level_conflict"] = "水鱼与本地 KB 不一致，取水鱼值"
            out["delta"] = round(self.delta or 0.0, 2)
        if self.ambiguous:
            out["level_join_ambiguous"] = "同名曲目匹配不唯一，未套用水鱼值，保留各谱面本地定数"
        return out


class LevelIndex:
    """一次装载；`rows` 保留每一张谱面（同名不合并），`df` 按曲名索引水鱼数据。

    装载完就只读，所有解析走内存。全库约 7 千张谱面，一次遍历远比重查询时反复
    JOIN 便宜；更重要的是优先级规则要能被单测逐条盯住，写成 SQL 视图就难解释了。
    """

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.rows: list[KbRow] = []
        self.by_id: dict[str, KbRow] = {}
        self.by_key: dict[tuple[str, str], dict[str, list[KbRow]]] = {}
        self.df: dict[tuple[str, str], dict[str, Any]] = {}
        self._level_ids: dict[str, dict[float, list[str]]] = {}
        #: 拟合定数：`sheet_id -> (fit_diff, 样本数)`（水鱼 `chart_stats`；没有就是空）
        self.fit_by_id: dict[str, tuple[float, int]] = {}
        #: 全服平均达成率：`sheet_id -> avg`（同一张表的 `avg` 列；没有就是空）
        self.avg_by_id: dict[str, float] = {}
        #: 水鱼 song_id -> {难度序号: (定数, 等级文本)}，来自 `df_chart`
        self.chart_index: dict[int, dict[int, tuple[float | None, str | None]]] = {}
        #: sheet_id -> 水鱼 song_id，只收 `df_chart_link.linked_by='internal_id'`
        self.link: dict[str, int] = {}
        self._load_kb(conn)
        self._load_df(conn)
        self._load_link(conn)
        self._load_fit(conn)

    # ------------------------------------------------------------------ 装载

    def _load_kb(self, conn: sqlite3.Connection) -> None:
        """一次 JOIN 出日服基线与 cn / intl 覆盖。

        `sheet_server_override` 不存在时用一列 NULL 顶上，SQL 形状保持不变 ——
        最小表结构的单测和真实库走同一条代码路径，不会出现「只在 CI 上跑过的分支」。
        只收标准 5 档难度：宴谱的难度是 `【協】` 这类标签，不参与定数反查。
        """
        has_override = _has_table(conn, "sheet_server_override")
        if has_override:
            cols = (
                "sh.id AS sheet_id, sh.type AS kb_type, sh.difficulty AS difficulty,"
                " sh.level AS level, sh.jp_baseline_level AS jp, sh.is_special AS is_special,"
                " o.internal_level AS cn, o.level AS cn_level,"
                " oi.internal_level AS intl, oi.level AS intl_level,"
                " s.title AS title"
            )
            join = (
                " LEFT JOIN sheet_server_override o ON o.sheet_id = sh.id AND o.server = 'cn'"
                " LEFT JOIN sheet_server_override oi ON oi.sheet_id = sh.id AND oi.server = 'intl'"
            )
        else:
            cols = (
                "sh.id AS sheet_id, sh.type AS kb_type, sh.difficulty AS difficulty,"
                " sh.level AS level, sh.jp_baseline_level AS jp, sh.is_special AS is_special,"
                " NULL AS cn, NULL AS cn_level, NULL AS intl, NULL AS intl_level,"
                " s.title AS title"
            )
            join = ""
        sql = (
            f"SELECT {cols} FROM songs s JOIN sheets sh ON sh.song_id = s.id{join}"
            " WHERE sh.difficulty IN (?,?,?,?,?)"
        )
        for r in conn.execute(sql, LEVEL_ORDER).fetchall():
            row = KbRow(
                sheet_id=r["sheet_id"],
                title=r["title"],
                kb_type=str(r["kb_type"]).lower(),
                difficulty=r["difficulty"],
                level=r["level"] or "",
                jp=_as_float(r["jp"]),
                cn=_as_float(r["cn"]),
                cn_level=r["cn_level"] or "",
                intl=_as_float(r["intl"]),
                intl_level=r["intl_level"] or "",
                has_override=r["cn"] is not None,
                is_special=bool(r["is_special"]),
            )
            self.rows.append(row)
            self.by_id[row.sheet_id] = row
            bucket = self.by_key.setdefault((_norm(row.title), row.kb_type), {})
            bucket.setdefault(row.difficulty, []).append(row)

    def _load_df(self, conn: sqlite3.Connection) -> None:
        """装载水鱼 `df_music`：`ds` / `levels` 是 JSON 数组，按 `LEVEL_ORDER` 对齐。

        表不存在直接返回（整体降级）；单行 JSON 坏掉只跳过那一行，不牵连整张表。
        同曲名同类型出现两条时标 `dup` 并保留第一条 —— 无法判断该用哪条，后续不套水鱼值。
        """
        try:
            rows = conn.execute("SELECT song_id, type, title, ds, levels FROM df_music").fetchall()
        except sqlite3.Error:                  # 未同步水鱼数据 → 整体降级
            return
        for r in rows:
            try:
                ds = json.loads(r["ds"] or "[]")
                levels = json.loads(r["levels"] or "[]")
            except json.JSONDecodeError:
                continue
            key = (_norm(r["title"]), kb_type(r["type"]))
            if key in self.df:                 # 同曲名同类型两条 → 标歧义
                self.df[key] = {**self.df[key], "dup": True}
                continue
            self.df[key] = {
                "song_id": r["song_id"],
                "type": r["type"],
                "title": r["title"],
                "ds": ds,
                "levels": levels,
            }

    def _load_link(self, conn: sqlite3.Connection) -> None:
        """装载 `df_chart` 的定数列与 `df_chart_link` 的谱面级直连。

        有直连的谱面按 (水鱼 song_id, 难度序号) 精确取值，不受同名曲歧义影响；
        没有直连的仍走原来的 (规范化曲名, 类型) 兜底。两张表都可能不存在（干净检出 / CI），
        缺失时整段跳过，行为与改造前一致。
        """
        if _has_table(conn, "df_chart"):
            try:
                rows = conn.execute("SELECT song_id, seq, ds, level_label FROM df_chart").fetchall()
            except sqlite3.Error:
                rows = []
            for r in rows:
                try:
                    seq = int(r["seq"])
                except (TypeError, ValueError):
                    continue
                if seq < 0 or seq >= len(LEVEL_ORDER):
                    continue
                self.chart_index.setdefault(int(r["song_id"]), {})[seq] = (
                    _as_float(r["ds"]),
                    r["level_label"],
                )
        if _has_table(conn, "df_chart_link"):
            try:
                rows = conn.execute(
                    "SELECT sheet_id, df_song_id FROM df_chart_link"
                    " WHERE linked_by = 'internal_id' AND df_song_id IS NOT NULL"
                ).fetchall()
            except sqlite3.Error:
                rows = []
            for r in rows:
                self.link[str(r["sheet_id"])] = int(r["df_song_id"])

    # ------------------------------------------------------------------ 解析

    def _load_fit(self, conn: sqlite3.Connection) -> None:
        """装载水鱼 `chart_stats` 的**拟合定数**（`fit_diff`）：`sheet_id -> (拟合, 样本数)`。

        拟合定数是「按真实成绩分布反推出来的难度」，和标称定数可以差 0.5 以上
        （例：`myth re：lease` 标称 14.5 / 拟合 13.81）。推分推荐以它为准，
        能在同一定数里优先挑到「标称高、实际好打」的谱面。

        只对齐**唯一**的 (曲名, 类型, 难度) 组：同名歧义时宁可不给拟合值，也不套错曲目。
        未同步 `df_chart_stat`（干净检出 / CI）时整段跳过，调用方回落标称定数。
        """
        if not _has_table(conn, "df_chart_stat"):
            return
        try:
            rows = conn.execute(
                "SELECT m.title AS title, m.type AS type, c.seq AS seq,"
                " c.fit_diff AS fit, c.cnt AS cnt, c.avg AS avg"
                " FROM df_chart_stat c JOIN df_music m ON m.song_id = c.song_id"
            ).fetchall()
        except sqlite3.Error:                  # 表在但结构不对 → 同样降级
            return
        for r in rows:
            fit = _as_float(r["fit"])
            avg = _as_float(r["avg"])
            try:
                seq = int(r["seq"])
            except (TypeError, ValueError):
                continue
            if seq < 0 or seq >= len(LEVEL_ORDER):
                continue
            key = (_norm(r["title"]), kb_type(r["type"]))
            if (self.df.get(key) or {}).get("dup"):   # 水鱼侧同名同类型重复 → 不套
                continue
            bucket = (self.by_key.get(key) or {}).get(LEVEL_ORDER[seq]) or []
            if len(bucket) != 1:               # 歧义（同名多谱）或 KB 里没有这张 → 不套拟合值
                continue
            sheet_id = bucket[0].sheet_id
            if fit is not None:
                self.fit_by_id[sheet_id] = (fit, int(r["cnt"] or 0))
            if avg is not None:
                self.avg_by_id[sheet_id] = avg

    def _is_ambiguous(self, row: KbRow) -> bool:
        """同名歧义判定：有 id 直连的谱面不存在歧义。

        判据两条：KB 侧同曲名同类型同难度不止一张，或水鱼侧标了 `dup`。
        任一条成立就没有唯一对应关系 —— 套上去可能改错曲，回落到各自 KB 值是唯一正确解。
        """
        if row.sheet_id in self.link:
            return False
        key = (_norm(row.title), row.kb_type)
        rows = (self.by_key.get(key) or {}).get(row.difficulty) or []
        df_entry = self.df.get(key)
        return len(rows) > 1 or bool(df_entry and df_entry.get("dup"))

    def _df_levels_by_id(self, sheet_id: str, difficulty: str) -> tuple[float | None, str | None]:
        """按谱面级直连取水鱼定数（没有直连返回 None）。"""
        song_id = self.link.get(sheet_id)
        if song_id is None:
            return None, None
        entry = self.chart_index.get(song_id) or {}
        pair = entry.get(LEVEL_ORDER.index(difficulty)) if difficulty in LEVEL_ORDER else None
        return pair if pair is not None else (None, None)

    def _df_levels(self, key: tuple[str, str], difficulty: str) -> tuple[float | None, str | None]:
        """按 (曲名, 类型) 兜底取水鱼定数。

        `ds` 数组比难度序号短、或值转不成浮点，都返回 `(None, None)` 表示「这条没有」——
        与「水鱼就是没同步」走同一条降级路径，调用方不用区分原因。
        """
        entry = self.df.get(key)
        if not entry:
            return None, None
        idx = LEVEL_ORDER.index(difficulty)
        ds = entry.get("ds") or []
        if idx >= len(ds):
            return None, None
        try:
            value = float(ds[idx])
        except (TypeError, ValueError):
            return None, None
        levels = entry.get("levels") or []
        return value, (str(levels[idx]) if idx < len(levels) else None)

    def resolve_row(self, row: KbRow, server: str = "cn") -> LevelResolution:
        """按一张 KB 谱面 + 指定服务器解析。

        水鱼是国服数据，只叠加在 `server='cn'` 上；jp / intl 用各自的 KB 覆盖或基线。
        同名歧义时一律用该谱面自己的 KB 值，宁可少一个水鱼值，也不能把值套到别的曲上。
        """
        key = (_norm(row.title), row.kb_type)
        ambiguous = self._is_ambiguous(row)
        levels_by_server = {s: row.level_for(s) for s in SERVERS}
        df_level, df_text = (None, None)
        if server == "cn":
            # 先走谱面级 id 直连（精确），拿不到再按曲名兜底
            df_level, df_text = self._df_levels_by_id(row.sheet_id, row.difficulty)
            if df_level is None and not ambiguous:
                df_level, df_text = self._df_levels(key, row.difficulty)
        if df_level is not None:
            levels_by_server["cn"] = df_level

        if df_level is None:
            # intl 只有「等级文本」覆盖、没有配套定数时，不能把日服基线的数值硬配上 intl 的
            # 等级标签（曾出现 level='9' + internal=10.7 自相矛盾）。
            # 有 intl 定数 → 成对输出；只有标签 → 文本沿用基线，另给 intl_level_label 提示。
            text = row.text_for(server)
            label_only = None
            if server == "intl" and row.intl is None and row.intl_level and row.intl_level != row.level:
                text = row.level
                label_only = row.intl_level
            return LevelResolution(
                internal_level=row.level_for(server),
                level_text=text,
                source=row.source_for(server),
                server=server,
                kb_internal_level=row.jp,
                kb_cn_internal_level=row.effective,
                levels_by_server=levels_by_server,
                ambiguous=ambiguous,
                intl_level_label=label_only,
            )
        conflict = row.effective is not None and abs(df_level - row.effective) > 1e-9
        return LevelResolution(
            internal_level=df_level,
            level_text=df_text or row.effective_text,
            source=SOURCE_DF,
            server=server,
            kb_internal_level=row.jp,
            kb_cn_internal_level=row.effective,
            df_internal_level=df_level,
            levels_by_server=levels_by_server,
            conflict=conflict,
            vs_jp_baseline=row.jp is not None and abs(df_level - row.jp) > 1e-9,
            delta=(df_level - row.effective) if (conflict and row.effective is not None) else None,
            ambiguous=False,
        )

    def resolve(self, title: str, kb_type_name: str, difficulty: str, server: str = "cn") -> LevelResolution | None:
        """按键解析（同名曲目只能取第一条；需要精确到谱面请用 `resolve_sheet`）。"""
        if difficulty not in LEVEL_ORDER:
            return None                        # 宴谱等非标准难度不参与
        rows = (self.by_key.get((_norm(title), str(kb_type_name).lower())) or {}).get(difficulty) or []
        if not rows:
            return None
        return self.resolve_row(rows[0], server)

    def resolve_sheet(self, sheet: Any, server: str = "cn") -> LevelResolution:
        """按 `Sheet` 对象解析（精确到谱面；找不到 KB 记录时按它自己的字段兜底）。

        兜底分支把 `source` 标成 `KB(日服基线)`：索引里没有这张谱面（宴谱就是这样），
        `Sheet.internal_level` 是它唯一的定数来源，标别的出处就是撒谎。
        """
        row = self.by_id.get(getattr(sheet, "id", ""))
        if row is not None:
            return self.resolve_row(row, server)
        internal = _as_float(getattr(sheet, "internal_level", None))
        return LevelResolution(
            internal_level=internal,
            level_text=getattr(sheet, "level", "") or None,
            source=SOURCE_KB_JP,
            server=server,
            kb_internal_level=internal,
            kb_cn_internal_level=internal,
            levels_by_server={s: internal for s in SERVERS},
        )

    # ------------------------------------------------------------------ 反查

    def level_ids(self, server: str = "cn") -> dict[float, list[str]]:
        """一次性算出「该服解析后定数 → 谱面 id」映射（每服每档只建一次）。

        键先 `round(..., 4)`：同一个定数经过不同路径可能差 1e-16，不归整就会出现
        「按 14.6 查不到 14.6」。`sheet_ids_at_level` 用同一个精度，两边必须一致。
        """
        if server not in self._level_ids:
            mapping: dict[float, list[str]] = {}
            for row in self.rows:
                res = self.resolve_row(row, server)
                if res.internal_level is None:
                    continue
                mapping.setdefault(round(float(res.internal_level), 4), []).append(row.sheet_id)
            self._level_ids[server] = mapping
        return self._level_ids[server]

    def sheet_ids_at_level(self, level: float, *, include_special: bool = False, server: str = "cn") -> list[str]:
        """某服解析后定数等于 `level` 的谱面 id；默认排除宴谱。

        查的是 `level_ids` 的键，所以两边都用 `round(..., 4)` —— 精度不一致就等于查空。
        """
        ids = self.level_ids(server).get(round(float(level), 4), [])
        if include_special:
            return list(ids)
        return [sid for sid in ids if not self.by_id[sid].is_special]

    def text_distribution(self, difficulty: str, server: str = "cn") -> dict[str, int]:
        """按**该服解析后的等级文本**统计分布（国服时水鱼优先）。"""
        dist: dict[str, int] = {}
        for row in self.rows:
            if row.difficulty != difficulty:
                continue
            res = self.resolve_row(row, server)
            text = res.level_text or row.text_for(server) or ""
            dist[text] = dist.get(text, 0) + 1
        return dist

    # ------------------------------------------------------------------ 冲突统计

    def report(self, *, limit: int = 50) -> dict[str, Any]:
        """冲突与歧义统计。

        冲突按 `|delta|` 降序，差值大的先看 —— 那才是真正要人工确认的。
        `limit` 只截断 `conflicts` / `ambiguous` 两个样例列表，不影响任何计数与占比。
        """
        by_source: dict[str, int] = {}
        conflicts: list[dict[str, Any]] = []
        ambiguous: list[dict[str, Any]] = []
        df_sheets = 0
        vs_jp = 0
        for row in self.rows:
            key = (_norm(row.title), row.kb_type)
            if self._is_ambiguous(row):
                by_source[row.source] = by_source.get(row.source, 0) + 1
                ambiguous.append({"title": key[0], "type": row.kb_type, "difficulty": row.difficulty})
                continue
            df_level, _text = self._df_levels_by_id(row.sheet_id, row.difficulty)
            if df_level is None:
                df_level, _text = self._df_levels(key, row.difficulty)
            if df_level is None:
                by_source[row.source] = by_source.get(row.source, 0) + 1
                continue
            df_sheets += 1
            by_source[SOURCE_DF] = by_source.get(SOURCE_DF, 0) + 1
            if row.jp is not None and abs(df_level - row.jp) > 1e-9:
                vs_jp += 1
            if row.effective is not None and abs(df_level - row.effective) > 1e-9:
                conflicts.append({
                    "title": key[0],
                    "type": row.kb_type,
                    "difficulty": row.difficulty,
                    "df": df_level,
                    "kb_cn": row.effective,
                    "kb_jp": row.jp,
                    "delta": round(df_level - row.effective, 2),
                })
        conflicts.sort(key=lambda c: -abs(c["delta"]))
        return {
            "matched_sheets": len(self.rows),
            "df_preferred_sheets": df_sheets,
            "by_source": by_source,
            "conflict_count": len(conflicts),
            "conflict_ratio": round(len(conflicts) / df_sheets, 4) if df_sheets else 0.0,
            "vs_jp_baseline_diff": vs_jp,
            "vs_jp_baseline_ratio": round(vs_jp / df_sheets, 4) if df_sheets else 0.0,
            "ambiguous_count": len(ambiguous),
            "conflicts": conflicts[:limit],
            "ambiguous": ambiguous[:limit],
            "policy": "冲突取水鱼(国服)；同名歧义不套用；KB 值保留在 kb_internal_level / kb_cn_internal_level 以便回查",
        }


# --------------------------------------------------------------------------- 模块级 API


# 进程内索引缓存：键是 (库路径, 水鱼快照时间)。满了直接弹最早插入的一条，
# 不维护 LRU 顺序 —— 命中率已经够高，记账的成本不值这个复杂度。
_CACHE: dict[tuple[str, str], LevelIndex] = {}
_CACHE_MAX = 8
# 难度排序用：与 LEVEL_ORDER 同序；不在表里的特殊难度给 9，一律排在最后。
_DIFF_RANK = {name: i for i, name in enumerate(LEVEL_ORDER)}


def _db_key(conn: sqlite3.Connection) -> tuple[str, str]:
    """缓存键 = (库文件路径, 水鱼 music 快照时间)。

    时间戳一变键就变，旧索引自然取不到 —— 重同步水鱼后不需要手工清缓存。
    表不存在时返回 `("", "")`：降级场景下索引里本来就没有水鱼内容，共用一个键无妨。
    """
    try:
        path = str(conn.execute("PRAGMA database_list").fetchone()[2] or "")
        stamp = conn.execute("SELECT MAX(fetched_at) FROM df_snapshot_meta WHERE key='music'").fetchone()[0] or ""
    except sqlite3.Error:
        return "", ""
    return path, str(stamp)


def get_index(conn: sqlite3.Connection) -> LevelIndex:
    """按 (库路径, 水鱼快照时间) 缓存；重新同步水鱼后自动失效。

    缓存满了弹最早插入的那条：同时开着的库不会有 8 个以上，真到了这个量，
    丢掉最旧的一份只是多花一次装载，不会出错。
    """
    key = _db_key(conn)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    index = LevelIndex(conn)
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = index
    return index


def has_df(conn: sqlite3.Connection) -> bool:
    """是否已同步水鱼数据（没有就整体降级到 KB 的日服基线）。"""
    try:
        return bool(conn.execute("SELECT 1 FROM df_music LIMIT 1").fetchone())
    except sqlite3.Error:
        return False


def resolve(conn: sqlite3.Connection, title: str, kb_type_name: str, difficulty: str, server: str = "cn") -> LevelResolution | None:
    """按 (曲名, 类型, 难度) 解析；找不到或难度不在标准 5 档里返回 None。

    返回 None 与「解析成功但定数缺失」是两件事：前者说明这张谱面不在索引里，
    后者会拿到一个 `internal_level` 为 None 的对象。调用方要分开处理。
    """
    return get_index(conn).resolve(title, kb_type_name, difficulty, server)


def resolve_sheet(conn: sqlite3.Connection, sheet: Any, server: str = "cn") -> LevelResolution:
    """按 `Sheet` 对象解析（精确到谱面）。"""
    return get_index(conn).resolve_sheet(sheet, server)


def members_at_level(
    conn: sqlite3.Connection, level: float, *, include_special: bool = False, server: str = "cn"
) -> list[tuple[Any, LevelResolution]]:
    """定数反查（按该服）：`[(Sheet, LevelResolution)]`。

    档位归属在内存索引里一次算好（`LevelIndex.level_ids(server)`），这里只做一次批量取回：
    水鱼改档的谱面（仅 cn）会从旧档消失、在新档出现；跨档汇总无漏无重。
    """
    from . import repo

    index = get_index(conn)
    ids = index.sheet_ids_at_level(float(level), include_special=include_special, server=server)
    out = [(sheet, index.resolve_sheet(sheet, server)) for sheet in repo.sheets_by_ids(conn, ids)]
    if include_special:
        # 宴谱是独立难度（`【…】`），不进主索引，单独按该服有效定数补进来
        seen = {getattr(sheet, "id", "") for sheet, _ in out}
        for sheet in repo.sheets_at_effective_level(conn, float(level), server=server, include_special=True):
            if sheet.is_special and getattr(sheet, "id", "") not in seen:
                out.append((sheet, index.resolve_sheet(sheet, server)))
    out.sort(key=lambda item: (item[0].type, _DIFF_RANK.get(item[0].difficulty, 9), item[0].title))
    return out


def text_distribution(conn: sqlite3.Connection, difficulty: str, server: str = "cn") -> dict[str, int] | None:
    """某难度的等级文本分布（按该服解析后）；水鱼数据缺失时返回 None，调用方回落 SQL。

    返回 None 而不是空 dict：空 dict 表示「这一档一张都没有」，两者不能混。
    """
    if not has_df(conn) and server == "cn":
        return None
    return get_index(conn).text_distribution(difficulty, server)


def sheet_ids_in_range(
    conn: sqlite3.Connection, low: float, high: float, *, include_special: bool = False, server: str = "cn"
) -> list[str] | None:
    """该服解析后定数落在 `[low, high]` 的谱面 id；未同步水鱼数据时返回 None（调用方回落 SQL）。"""
    if not has_df(conn) and server == "cn":
        return None
    index = get_index(conn)
    ids: list[str] = []
    for level, bucket in index.level_ids(server).items():
        if low - 1e-9 <= level <= high + 1e-9:
            ids.extend(bucket)
    if not include_special:
        ids = [sid for sid in ids if sid in index.by_id and not index.by_id[sid].is_special]
    return ids


def resolved_level_of(conn: sqlite3.Connection, sheet_id: str, server: str = "cn") -> LevelResolution | None:
    """按 sheet id 取解析结果（按该服）；索引里没有（如宴谱）时返回 None。

    与 `resolve_sheet` 的差别：这里只有 id，没有 `Sheet` 对象可以兜底，
    所以查不到就是返回 None，不编造一个定数。
    """
    index = get_index(conn)
    row = index.by_id.get(sheet_id)
    if row is None:
        return None
    return index.resolve_row(row, server)


def fitted_level(conn: sqlite3.Connection, sheet_id: str) -> tuple[float, int] | None:
    """该谱面的**拟合定数** `(fit_diff, 样本数)`；没有水鱼 `chart_stats` 数据时返回 None。

    拟合定数 = 水鱼 `/chart_stats` 按真实成绩分布反推的难度（有 0.5 以上的偏差很常见），
    推分推荐以它为准：同一定数里优先挑「拟合 < 标称」的谱面（标称高、实际好打）。
    """
    return get_index(conn).fit_by_id.get(sheet_id)


def chart_avg(conn: sqlite3.Connection, sheet_id: str) -> float | None:
    """该谱面的**全服平均达成率**（水鱼 `chart_stats.avg`，百分数，如 `99.27`）；没有数据返回 None。

    它反映大家在这张谱上实际打成多少：≥100% 说明普遍 SSS 以上，
    ＜99% 说明多数只有 S/S+ —— 推荐练习时用它决定「稳区 / 挑战」。
    """
    return get_index(conn).avg_by_id.get(sheet_id)


def report(conn: sqlite3.Connection, *, limit: int = 50) -> dict[str, Any]:
    """水鱼合并报告，额外附上这次用到的水鱼快照时间。

    时间戳要带上，否则报告里的数字对不上是哪次同步的结果 —— 换过快照之后
    「冲突 2 条」到底是旧数据还是新数据，没法判断。
    """
    rep = get_index(conn).report(limit=limit)
    rep["waterfish_snapshot"] = _db_key(conn)[1]
    return rep
