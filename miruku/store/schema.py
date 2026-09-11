"""SQLite 连接、建表，以及派生表的行构造与幂等写入 SQL。

`miruku.store.db` 的实现模块，门面见 `db.py`。

保证：`SCHEMA` 就是目标结构，`init_schema` 只对新库「一步到位」；老库结构不对直接抛错，
要求先跑 `scripts/migrate.py --up`，不留下半新半旧的状态 —— 在老库上无脑
`CREATE IF NOT EXISTS` 会把迁移该做的事提前做掉一半，随后 migrate 反而因为表已存在而失败。
派生表的写入 SQL 全部 `ON CONFLICT ... DO UPDATE`，同一份 dxdata 重跑结果是幂等的。

不负责：不装载、不打补丁（`loader.py`）、不做增量比对（`sync.py`）、不定义算分规则
（`miruku/domain/`），只把算好的行落库。数据库本身是产物，可删可重建（`docs/data.md §3.4`）。
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from miruku.domain.tolerance import (
    FORMULA_VERSION,
    TARGET_RATES,
    compute_tolerance,
    normalize_note_counts,
    sum_mismatch,
)

# 目标结构。只允许 CREATE ... IF NOT EXISTS；结构变更一律走 migrations/，
# 并同步改文件末尾的 SCHEMA_VERSION。
SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS versions (
    version      TEXT PRIMARY KEY,
    abbr         TEXT,
    release_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS songs (
    id            TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    artist        TEXT,
    category      TEXT,
    bpm           REAL,
    debut_version TEXT,      -- 乐曲首次收录版本（原 version），B15/B35 不使用
    is_new        INTEGER,
    is_locked     INTEGER,
    reading       TEXT       -- NULL = 源无此字段
);

CREATE TABLE IF NOT EXISTS sheets (
    id                TEXT PRIMARY KEY,
    song_id           TEXT NOT NULL,
    type              TEXT NOT NULL,
    difficulty        TEXT NOT NULL,
    level             TEXT,
    jp_baseline_level REAL,               -- dxdata 基线是日服值；国服值由 df_merge 投影，别直接当国服用
    note_count        INTEGER,            -- 物量以本列为准；NULL = 源缺 total，不要写成 0
    note_designer     TEXT,
    version           TEXT,               -- 谱面版本，B15/B35 按它归类
    release_date      TEXT,               -- 全局/日服上线日；分服日见 sheet_server_availability
    server_ids        TEXT NOT NULL DEFAULT '',  -- 原序；'' = 全服下架
    is_special        INTEGER NOT NULL DEFAULT 0, -- 与 level 的 '?' 后缀等价
    internal_id       INTEGER,            -- 水鱼曲级 song_id（DX = 原 id + 10000）
    CHECK (type IN ('std','dx','utage','utage2p')),
    CHECK (is_special IN (0,1)),
    CHECK (jp_baseline_level IS NULL OR (jp_baseline_level >= 0 AND jp_baseline_level <= 15.0)),
    CHECK (note_count IS NULL OR note_count >= 0)
);
CREATE INDEX IF NOT EXISTS idx_sheets_song ON sheets(song_id);
CREATE INDEX IF NOT EXISTS idx_sheets_level ON sheets(jp_baseline_level);
CREATE INDEX IF NOT EXISTS idx_sheets_version ON sheets(version);
CREATE INDEX IF NOT EXISTS idx_sheets_dfid ON sheets(internal_id);

CREATE TABLE IF NOT EXISTS cn_songs (
    song_id         TEXT PRIMARY KEY,
    cn_version      TEXT NOT NULL,
    cn_release_date TEXT         -- 国服上线日；源里没有，恒为 NULL，别用 cn_version 推算
);
CREATE TABLE IF NOT EXISTS aliases (
    song_id  TEXT NOT NULL,
    name     TEXT NOT NULL,
    source   TEXT,          -- site / manual-2026-11-27 / rules-5-alias-supplement …
    added_at TEXT,
    UNIQUE (song_id, name)  -- 去重放在 DDL，init_schema 没有副作用
);
CREATE INDEX IF NOT EXISTS idx_aliases_name ON aliases(name);
CREATE INDEX IF NOT EXISTS idx_aliases_song ON aliases(song_id);

CREATE TABLE IF NOT EXISTS tags (
    id          TEXT PRIMARY KEY,
    name        TEXT,
    description TEXT,
    group_id    TEXT
);

CREATE TABLE IF NOT EXISTS tag_sheets (
    song_id    TEXT,
    sheet_id   TEXT,
    sheet_type TEXT,
    difficulty TEXT,
    tag_id     TEXT,
    UNIQUE (song_id, sheet_id, tag_id)   -- 同一 (song_id, sheet_id, tag_id) 只留一行
);
CREATE INDEX IF NOT EXISTS idx_tag_sheets_sheet ON tag_sheets(sheet_id);

-- ==== 谱面详情派生表（增量迁移）====
-- 只用 CREATE ... IF NOT EXISTS；不 ALTER / DROP 既有表。

-- 1) 物量分解
CREATE TABLE IF NOT EXISTS sheet_note_counts (
    sheet_id   TEXT PRIMARY KEY,
    tap        INTEGER NOT NULL,
    hold       INTEGER NOT NULL,
    slide      INTEGER NOT NULL,
    touch      INTEGER NOT NULL DEFAULT 0,
    break      INTEGER NOT NULL,
    total      INTEGER NOT NULL,
    source     TEXT,
    fetched_at TEXT,
    CHECK (tap >= 0 AND hold >= 0 AND slide >= 0 AND touch >= 0 AND break >= 0 AND total >= 0),
    CHECK (tap + hold + slide + touch + break = total)
);
CREATE INDEX IF NOT EXISTS idx_note_counts_total ON sheet_note_counts(total);

-- 2) 分数线（6 档目标）
CREATE TABLE IF NOT EXISTS sheet_tolerance (
    sheet_id   TEXT NOT NULL,
    target_rate REAL NOT NULL,
    allowed_loss REAL NOT NULL,
    tap_great INTEGER NOT NULL, tap_good INTEGER NOT NULL, tap_miss INTEGER NOT NULL,
    hold_great INTEGER NOT NULL, hold_good INTEGER NOT NULL, hold_miss INTEGER NOT NULL,
    slide_great INTEGER NOT NULL, slide_good INTEGER NOT NULL, slide_miss INTEGER NOT NULL,
    touch_great INTEGER NOT NULL, touch_good INTEGER NOT NULL, touch_miss INTEGER NOT NULL,
    max_break50 INTEGER NOT NULL,
    max_break100 INTEGER NOT NULL,
    break50_per_tap_great REAL NOT NULL,
    formula_version TEXT NOT NULL,
    source TEXT NOT NULL,             -- derived / page
    fetched_at TEXT,
    PRIMARY KEY (sheet_id, target_rate),
    CHECK (target_rate > 0 AND target_rate <= 101),
    CHECK (allowed_loss >= 0)
);
CREATE INDEX IF NOT EXISTS idx_tolerance_target ON sheet_tolerance(target_rate);

-- 3) 版本内定数历史
CREATE TABLE IF NOT EXISTS sheet_level_history (
    sheet_id       TEXT NOT NULL,
    version        TEXT NOT NULL,
    internal_level REAL NOT NULL,
    source         TEXT,
    fetched_at     TEXT,
    PRIMARY KEY (sheet_id, version)
);
CREATE INDEX IF NOT EXISTS idx_level_history_version ON sheet_level_history(version);

-- 4) 分服等级/版本覆盖（来自 serverOverrides；没有日期）
CREATE TABLE IF NOT EXISTS sheet_server_override (
    sheet_id       TEXT NOT NULL,
    server         TEXT NOT NULL,
    level          TEXT,
    internal_level REAL,
    version        TEXT,
    source         TEXT,
    fetched_at     TEXT,
    PRIMARY KEY (sheet_id, server),
    CHECK (server IN ('jp','intl','usa','cn'))
);
CREATE INDEX IF NOT EXISTS idx_server_override_server ON sheet_server_override(server);

-- 5) 分服上线日期：表名与 date_kind 一起说明「这是全局日期代理，不是某服真实上线日」
CREATE TABLE IF NOT EXISTS sheet_server_availability (
    sheet_id     TEXT NOT NULL,
    server       TEXT NOT NULL,
    release_date TEXT,                 -- NULL = 未知
    date_kind    TEXT NOT NULL DEFAULT 'global_proxy',  -- global_proxy / official
    source       TEXT,                 -- global-releaseDate / official / community / manual
    source_url   TEXT,
    fetched_at   TEXT,
    PRIMARY KEY (sheet_id, server),
    CHECK (server IN ('jp','intl','usa','cn')),
    CHECK (date_kind IN ('global_proxy','official')),
    CHECK (release_date IS NULL OR release_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);
CREATE INDEX IF NOT EXISTS idx_server_avail_server ON sheet_server_availability(server);
CREATE INDEX IF NOT EXISTS idx_server_avail_kind ON sheet_server_availability(date_kind);

-- 6) 账号绑定（并入原先 store/bindings.py 里的建表语句；不随 load_dataset 清空）
CREATE TABLE IF NOT EXISTS bindings (
    user_key     TEXT PRIMARY KEY,
    platform     TEXT NOT NULL,
    qq           TEXT,
    token_fp     TEXT,          -- sha256 前 16 位，只存指纹不存明文 token
    created_at   TEXT NOT NULL,
    last_sync_at TEXT,
    last_rating  INTEGER,
    note         TEXT
);

-- 7) 标准谱面视图：宴谱不参与 Rating 与定数反查
CREATE VIEW IF NOT EXISTS v_standard_sheets AS
SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count,
       note_designer, version, release_date, server_ids, is_special, internal_id
FROM sheets
WHERE is_special = 0
  AND difficulty IN ('basic','advanced','expert','master','remaster');

-- ==== 百科（主库常驻的 7 张表）====
-- 6 张语义表逐行带 site / source_url / license / fetched_at，缺一即插入失败。
CREATE TABLE IF NOT EXISTS wiki_article (
    article_id  INTEGER PRIMARY KEY,
    file        TEXT NOT NULL UNIQUE,
    site        TEXT NOT NULL,
    title       TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    license_url TEXT,
    fetched_at  TEXT NOT NULL,
    sha256      TEXT NOT NULL,
    chars       INTEGER NOT NULL,
    line_count  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS wiki_section (
    section_id    INTEGER PRIMARY KEY,
    article_id    INTEGER NOT NULL,
    seq           INTEGER NOT NULL,
    path          TEXT NOT NULL,
    heading_level INTEGER NOT NULL CHECK (heading_level IN (2,3)),
    text          TEXT NOT NULL,
    stale         INTEGER NOT NULL DEFAULT 0 CHECK (stale IN (0,1)),
    site          TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    license       TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    UNIQUE (article_id, seq)
);

CREATE TABLE IF NOT EXISTS wiki_term (
    term_id    INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL,
    term       TEXT NOT NULL,
    definition TEXT NOT NULL,
    site       TEXT NOT NULL,
    source_url TEXT NOT NULL,
    license    TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_term_section ON wiki_term(section_id);

CREATE TABLE IF NOT EXISTS wiki_mechanic (
    mechanic_id INTEGER PRIMARY KEY,
    section_id  INTEGER NOT NULL,
    name        TEXT NOT NULL,
    description TEXT NOT NULL,
    state       TEXT NOT NULL CHECK (state IN ('现行','已取消','日服有国服未实装','已下架')),
    site        TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_mechanic_state ON wiki_mechanic(state);

CREATE TABLE IF NOT EXISTS wiki_server_diff (
    diff_id     INTEGER PRIMARY KEY,
    section_id  INTEGER NOT NULL,
    dimension   TEXT NOT NULL CHECK (dimension IN ('框体','账号','判定','收录','机制','曲目','系统')),
    summary     TEXT NOT NULL,
    site        TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_diff_dimension ON wiki_server_diff(dimension);

CREATE TABLE IF NOT EXISTS wiki_version_note (
    note_id     INTEGER PRIMARY KEY,
    section_id  INTEGER NOT NULL,
    version     TEXT NOT NULL,
    note        TEXT NOT NULL,
    site        TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_version_note_version ON wiki_version_note(version);

CREATE TABLE IF NOT EXISTS wiki_claim (
    claim_id        INTEGER PRIMARY KEY,
    section_id      INTEGER NOT NULL,
    claim_type      TEXT NOT NULL CHECK (claim_type IN ('定数','等级','物量','收录','规模','版本')),
    subject         TEXT NOT NULL,
    value_text      TEXT NOT NULL,
    value_num       REAL,
    compared_table  TEXT,
    compared_key    TEXT,
    compared_value  TEXT,
    conflict_with   TEXT NOT NULL CHECK (conflict_with IN ('match','mismatch','no_counterpart')),
    site            TEXT NOT NULL,
    source_url      TEXT NOT NULL,
    license         TEXT NOT NULL,
    fetched_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_wiki_claim_conflict ON wiki_claim(conflict_with);
CREATE INDEX IF NOT EXISTS idx_wiki_claim_section ON wiki_claim(section_id);
"""


#: 派生表：`load_dataset(clear=True)` 时一并清空，避免旧派生行残留（只清这些，不动主表）。
DETAIL_TABLES: tuple[str, ...] = (
    "sheet_note_counts",
    "sheet_tolerance",
    "sheet_level_history",
    "sheet_server_override",
    "sheet_server_availability",
)

#: `load_dataset(clear=True)` 清空的主表。`bindings` / `cn_songs` / `wiki_*` / `df_*` 不在其中：
#: 清库是为了换 dxdata 快照，不该顺手丢掉绑定关系与百科快照。
_BASE_TABLES: tuple[str, ...] = ("versions", "songs", "sheets", "aliases", "tags", "tag_sheets")


class _LockedConnection(sqlite3.Connection):
    """给连接加可重入锁：FastAPI 的同步端点跑在线程池里，会跨线程共用一条连接。

    锁是**类属性**，所以所有连接实例共用同一把 —— 实际只开一两条连接，共用一把比按实例
    分配更简单，也不会出现「A 连接等 B 连接」的环形等待。
    """

    _lock = threading.RLock()

    def execute(self, *args, **kwargs):
        with self._lock:
            return super().execute(*args, **kwargs)

    def executemany(self, *args, **kwargs):
        with self._lock:
            return super().executemany(*args, **kwargs)

    def executescript(self, *args, **kwargs):
        with self._lock:
            return super().executescript(*args, **kwargs)


def connect(path: str | Path) -> sqlite3.Connection:
    """开一条带锁的连接，`row_factory` 设为 `sqlite3.Row`（按列名取值）。

    传 `Path` 时顺带建父目录；`:memory:` 不建目录（它没有父目录）。
    `check_same_thread=False` 必须配上面的连接级锁，否则跨线程共用在 CPython 下会偶发崩。
    """
    if isinstance(path, Path) and str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False + 连接级锁：多线程（FastAPI 线程池）下安全
    conn = sqlite3.connect(str(path), check_same_thread=False, factory=_LockedConnection)
    conn.row_factory = sqlite3.Row
    return conn


def _user_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return bool(
        conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    )


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def init_schema(conn: sqlite3.Connection) -> None:
    """建表：新库直接建目标结构；**老库必须先迁移**，否则明确报错而不是留下半新半旧的结构。

    为什么不再无脑 `CREATE IF NOT EXISTS`：SCHEMA 已含新表（df_chart / wiki_*）与新列，
    在老库上跑会把「迁移该做的事」提前做掉一半，随后 migrate 会因为表已存在而失败。
    """
    has_sheets = _has_table(conn, "sheets")
    if has_sheets and "jp_baseline_level" not in _columns(conn, "sheets"):
        raise RuntimeError(
            "数据库结构过旧（sheets.internal_level 仍在）：先运行 "
            "`uv run python scripts/migrate.py --up`"
        )
    version = _user_version(conn)
    if version and version < SCHEMA_VERSION:
        raise RuntimeError(
            f"数据库 schema 版本过旧（user_version={version} < {SCHEMA_VERSION}）：先运行 "
            "`uv run python scripts/migrate.py --up`"
        )
    fresh = not has_sheets
    conn.executescript(SCHEMA)
    if fresh:
        # 新建库 = 目标结构，直接标到最新版本，避免被 migrate 再"迁移"一次
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


@dataclass(frozen=True)
class DetailStats:
    """一次派生写入的计数。`unavailable` 是物量缺失、`mismatch` 是分解之和不等 total 的张数。"""

    note_counts: int
    tolerance: int
    level_history: int
    server_override: int
    server_release: int
    unavailable: int


def detail_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """5 张派生表的行数，按 `DETAIL_TABLES` 顺序返回。

    表不存在会抛 `OperationalError`，不做兜底 —— 派生表缺了说明建库没走完，
    这时返回一堆 0 只会让人以为数据是空的。
    """
    return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in DETAIL_TABLES}


def _upsert(conn: sqlite3.Connection, sql: str, rows: Sequence[tuple[Any, ...]]) -> None:
    # 空列表直接返回：没有要写的行时不必走一次 executemany。
    if rows:
        conn.executemany(sql, rows)


# 下面五段写入 SQL 全部 `ON CONFLICT ... DO UPDATE`：同一份 dxdata 重跑多少次，
# 表内容都只取决于最后一次输入，不会翻倍也不会留下旧版本的行。
_UPSERT_NOTE_COUNTS = """
INSERT INTO sheet_note_counts(sheet_id, tap, hold, slide, touch, break, total, source, fetched_at)
VALUES (?,?,?,?,?,?,?,?,?)
ON CONFLICT(sheet_id) DO UPDATE SET
    tap=excluded.tap, hold=excluded.hold, slide=excluded.slide, touch=excluded.touch,
    break=excluded."break", total=excluded.total, source=excluded.source, fetched_at=excluded.fetched_at
"""


_UPSERT_TOLERANCE = """
INSERT INTO sheet_tolerance(
    sheet_id, target_rate, allowed_loss,
    tap_great, tap_good, tap_miss, hold_great, hold_good, hold_miss,
    slide_great, slide_good, slide_miss, touch_great, touch_good, touch_miss,
    max_break50, max_break100, break50_per_tap_great, formula_version, source, fetched_at)
VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(sheet_id, target_rate) DO UPDATE SET
    allowed_loss=excluded.allowed_loss,
    tap_great=excluded.tap_great, tap_good=excluded.tap_good, tap_miss=excluded.tap_miss,
    hold_great=excluded.hold_great, hold_good=excluded.hold_good, hold_miss=excluded.hold_miss,
    slide_great=excluded.slide_great, slide_good=excluded.slide_good, slide_miss=excluded.slide_miss,
    touch_great=excluded.touch_great, touch_good=excluded.touch_good, touch_miss=excluded.touch_miss,
    max_break50=excluded.max_break50, max_break100=excluded.max_break100,
    break50_per_tap_great=excluded.break50_per_tap_great,
    formula_version=excluded.formula_version, source=excluded.source, fetched_at=excluded.fetched_at
"""


_UPSERT_LEVEL_HISTORY = """
INSERT INTO sheet_level_history(sheet_id, version, internal_level, source, fetched_at)
VALUES (?,?,?,?,?)
ON CONFLICT(sheet_id, version) DO UPDATE SET
    internal_level=excluded.internal_level, source=excluded.source, fetched_at=excluded.fetched_at
"""


_UPSERT_SERVER_OVERRIDE = """
INSERT INTO sheet_server_override(sheet_id, server, level, internal_level, version, source, fetched_at)
VALUES (?,?,?,?,?,?,?)
ON CONFLICT(sheet_id, server) DO UPDATE SET
    level=excluded.level, internal_level=excluded.internal_level, version=excluded.version,
    source=excluded.source, fetched_at=excluded.fetched_at
"""


@dataclass
class DetailRows:
    """5 张派生表的待写入行（`load_sheet_details` 与差异比对共用同一套派生）。

    `unavailable` / `mismatch` 不写进任何表，但必须出现在报告里：
    一张谱面的物量缺失和物量自相矛盾是两种问题，静默丢掉就等于假装数据是全的。
    """

    note_counts: list[tuple[Any, ...]] = field(default_factory=list)
    tolerance: list[tuple[Any, ...]] = field(default_factory=list)
    level_history: list[tuple[Any, ...]] = field(default_factory=list)
    server_override: list[tuple[Any, ...]] = field(default_factory=list)
    server_release: list[tuple[Any, ...]] = field(default_factory=list)
    unavailable: int = 0
    mismatch: list[str] = field(default_factory=list)


def collect_detail_rows(
    data: Mapping[str, Any],
    *,
    formula_version: str = FORMULA_VERSION,
    fetched_at: str | None = None,
) -> DetailRows:
    """从 dxdata 派生物量/分数线/定数历史/分服覆盖（不碰 DB）。

    - `noteCounts.total` 缺失：只计 `unavailable`，不写物量、不生成分数线 ——
      没有分母就既算不出容差也不该猜（`domain/tolerance.py` 有一条同样的边界）；
    - 分解之和 ≠ `total`：记进 `mismatch` 并整张跳过，因为按错误的分母算出来的容差表
      表面上完全正常，查不出来；
    - `touch` 缺失按 0（STD 没有 TOUCH，不是未知）；
    - 分服日期表恒空：源里没有分服日期，不要用全局 `releaseDate` 回填
      （要回填走 `collect_server_release_rows`，那里会标 `global_proxy`）。
    """
    fetched = fetched_at or datetime.now(UTC).isoformat()
    out = DetailRows()
    for sheet in _iter_sheets(data):
        sheet_id = sheet.get("id")
        if not sheet_id:
            continue
        note_counts = normalize_note_counts(sheet.get("noteCounts"))
        if note_counts is None:
            out.unavailable += 1
        elif sum_mismatch(note_counts):
            out.mismatch.append(str(sheet_id))
        else:
            out.note_counts.append(
                (sheet_id, note_counts["tap"], note_counts["hold"], note_counts["slide"],
                 note_counts["touch"], note_counts["break"], note_counts["total"], "dxdata", fetched)
            )
            for target in TARGET_RATES:
                row = compute_tolerance(note_counts, target)
                if row is None:
                    continue
                out.tolerance.append(
                    (sheet_id, row["target_rate"], row["allowed_loss"],
                     row["tap_great"], row["tap_good"], row["tap_miss"],
                     row["hold_great"], row["hold_good"], row["hold_miss"],
                     row["slide_great"], row["slide_good"], row["slide_miss"],
                     row["touch_great"], row["touch_good"], row["touch_miss"],
                     row["max_break50"], row["max_break100"], row["break50_per_tap_great"],
                     formula_version, "derived", fetched)
                )

        multiver = sheet.get("multiverInternalLevelValue") or {}
        if isinstance(multiver, Mapping):
            for version, level in multiver.items():
                if level is None:
                    continue
                out.level_history.append((sheet_id, version, float(level), "dxdata", fetched))

        overrides = sheet.get("serverOverrides") or {}
        if isinstance(overrides, Mapping):
            for server, override in overrides.items():
                if server not in _SERVERS or not isinstance(override, Mapping):
                    continue
                internal = override.get("levelValue")
                out.server_override.append(
                    (sheet_id, server, override.get("level"),
                     float(internal) if internal is not None else None,
                     override.get("version"), "dxdata", fetched)
                )
    return out


def _iter_sheets(data: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
    """按曲库顺序逐张产出谱面；`sheets` 为 None 的曲直接跳过。"""
    for song in data.get("songs", []):
        yield from song.get("sheets") or []


#: 服代号：与 `sheet_server_override` / `sheet_server_availability` 的 CHECK 约束一一对应，
#: 加一个服要同时改 SCHEMA、这里和 `domain/models.py` 的语义说明。
_SERVERS = frozenset({"jp", "intl", "usa", "cn"})


_UPSERT_SERVER_RELEASE = """
INSERT INTO sheet_server_availability(sheet_id, server, release_date, date_kind, source, source_url, fetched_at)
VALUES (?,?,?,?,?,?,?)
ON CONFLICT(sheet_id, server) DO UPDATE SET
    release_date=excluded.release_date, date_kind=excluded.date_kind, source=excluded.source,
    source_url=excluded.source_url, fetched_at=excluded.fetched_at
"""


#: 用「全局 releaseDate」填充分服日期时的 source 标记（非官方分服日期，可追溯）
SERVER_RELEASE_GLOBAL_SOURCE = "global-releaseDate"
SERVER_RELEASE_DEFAULT_URL = "https://miruku.dxrating.net/api/v1/dxdata"

#: `sheet_server_availability.date_kind` 的两个取值
DATE_KIND_GLOBAL_PROXY = "global_proxy"
DATE_KIND_OFFICIAL = "official"

#: 目标 schema 版本（与 `migrations/` 的最大 user_version 一致）。
#: 新建库直接建目标结构并把 user_version 设到这里；老库必须走 `scripts/migrate.py --up`。
#: 加结构改动 = 加一条迁移 + 改这个数，两件事必须同一个提交。
SCHEMA_VERSION = 12


def collect_server_release_rows(
    data: Mapping[str, Any],
    *,
    source: str = SERVER_RELEASE_GLOBAL_SOURCE,
    source_url: str = SERVER_RELEASE_DEFAULT_URL,
    fetched_at: str | None = None,
) -> list[tuple[Any, ...]]:
    """派生 `sheet_server_availability` 行：每张谱面 × `serverIds` 里的每个可游玩服务器。

    源里没有分服日期，这里复制的仍是**全局** `releaseDate`，所以一律标
    `date_kind='global_proxy'`；只有来源确实是官方分服数据时才写 `'official'`。
    """
    fetched = fetched_at or datetime.now(UTC).isoformat()
    rows: list[tuple[Any, ...]] = []
    for sheet in _iter_sheets(data):
        sheet_id = sheet.get("id")
        date = sheet.get("releaseDate")
        if not sheet_id or not date:
            continue
        for server in sheet.get("serverIds") or []:
            if server in _SERVERS:
                rows.append((sheet_id, server, date, DATE_KIND_GLOBAL_PROXY, source, source_url, fetched))
    return rows
