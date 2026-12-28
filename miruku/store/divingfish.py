"""水鱼（Diving-Fish）数据落地：`df_*` 表与同步写入。

保证：`df_*` 表独立命名，不改写 `songs` / `sheets` / 别名等主表 —— 水鱼数据出问题
最多让 `df_merge` 降级，不会污染主库。写入要么幂等 upsert，要么追加式：
成绩快照按 `(username, fetched_at)` 追加，同秒重复写会覆盖同一条，但不会丢历史。
每行都带 `source_url` + `fetched_at`，任何一个数字都能追回它来自哪次抓取。

不负责：不发网络请求（抓取在 `miruku/adapters/` 与 `scripts/df_sync.py`）、
不算 Rating、不判断谁能看谁的成绩（读权限在工具层，本模块只按 `subject` 参数过滤）。

设计边界：
- 公开数据（曲目 / 谱面统计 / 公开 rating 榜）可全量入库；
- 用户成绩只入库**已授权**用户，且读路径必须按 `subject` 过滤，不能「取全库最新一条」；
- 令牌**不入库**：`df_token` 只存指纹、scope、过期时间，明文靠 `data/secrets/` 单文件。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

SCHEMA = """
-- 公开数据：曲目（源 /music_data，一行 = 一首歌的一种谱面类型）
CREATE TABLE IF NOT EXISTS df_music (
    song_id    INTEGER NOT NULL,
    type       TEXT NOT NULL,             -- SD / DX
    title      TEXT NOT NULL,
    artist     TEXT,
    genre      TEXT,
    bpm        INTEGER,
    version    TEXT,                      -- basic_info.from
    is_new     INTEGER,
    ds         TEXT,                      -- JSON 数组（定数）
    levels     TEXT,                      -- JSON 数组（等级文本）
    cids       TEXT,                      -- JSON 数组（谱面 id）
    charts     TEXT,                      -- JSON 数组（notes / charter）
    raw        TEXT,                      -- 整条原始 JSON，便于回查
    source_url TEXT,
    fetched_at TEXT,
    PRIMARY KEY (song_id, type)
);
CREATE INDEX IF NOT EXISTS idx_df_music_title ON df_music(title);

-- 公开数据：谱面统计（源 /chart_stats → charts）
CREATE TABLE IF NOT EXISTS df_chart_stat (
    song_id     INTEGER NOT NULL,
    seq         INTEGER NOT NULL,         -- 该曲在源数组中的序号（源无 level_index）
    level_label TEXT,                     -- 源 diff 字段，如 "13+"
    cnt         INTEGER,
    fit_diff    REAL,
    avg         REAL,
    avg_dx      REAL,
    std_dev     REAL,
    dist        TEXT,                     -- JSON
    fc_dist     TEXT,                     -- JSON
    source_url  TEXT,
    fetched_at  TEXT,
    PRIMARY KEY (song_id, seq)
);

-- 公开数据：等级维度汇总（源 /chart_stats → diff_data）
CREATE TABLE IF NOT EXISTS df_diff_data (
    level_label  TEXT PRIMARY KEY,
    achievements REAL,
    dist         TEXT,
    source_url   TEXT,
    fetched_at   TEXT
);

-- 公开数据：公开用户 rating 榜（源 /rating_ranking；仅统计用途，不据此反查成绩）
CREATE TABLE IF NOT EXISTS df_rating_ranking (
    username   TEXT PRIMARY KEY,
    ra         INTEGER,
    fetched_at TEXT
);

-- 版本计数 / 强缓存（etag 原样保存，含 W/ 前缀与双引号）
CREATE TABLE IF NOT EXISTS df_snapshot_meta (
    key        TEXT PRIMARY KEY,          -- music / chart_stats / rating_ranking
    etag       TEXT,
    sha256     TEXT,
    row_count  INTEGER,
    fetched_at TEXT,
    source_url TEXT
);

-- 授权用户资料（仅已授权用户）
CREATE TABLE IF NOT EXISTS df_player (
    username     TEXT PRIMARY KEY,
    nickname     TEXT,
    rating       INTEGER,
    additional_rating INTEGER,
    plate        TEXT,
    mask         INTEGER,
    privacy      INTEGER,
    bind_qq_masked TEXT,                  -- 只存脱敏 QQ
    raw          TEXT,
    source_url   TEXT,
    fetched_at   TEXT
);

-- 授权用户成绩快照（追加式，不覆盖）
-- subject：成绩归属主体（`ref:<sha256>` / `sub:<id>` / `default`）。
-- 读路径必须按 subject 过滤，不能「取全库最新一条」，否则多账号/群聊场景会串号。
CREATE TABLE IF NOT EXISTS df_player_snapshot (
    username    TEXT NOT NULL,
    fetched_at  TEXT NOT NULL,
    rating      INTEGER,
    record_count INTEGER,
    filters     TEXT,                     -- 请求的过滤条件（含服务端 filters 回显）
    payload     TEXT NOT NULL,            -- 原始 JSON
    source_url  TEXT,
    subject     TEXT NOT NULL DEFAULT '', -- 归属主体；'' = 历史遗留（未标注）
    PRIMARY KEY (username, fetched_at)
);

-- 令牌元信息（**不存明文**；明文只在 data/secrets/ 的单文件里）
CREATE TABLE IF NOT EXISTS df_token (
    subject     TEXT PRIMARY KEY,
    token_fp    TEXT,                     -- sha256 前 16 位
    scope       TEXT,
    expires_at  REAL,
    mode        TEXT,                     -- confidential / public
    updated_at  TEXT
);

-- 配额记账（429 前主动停）
CREATE TABLE IF NOT EXISTS df_quota_log (
    day      TEXT NOT NULL,               -- UTC 自然日 YYYY-MM-DD
    hour     TEXT NOT NULL,               -- UTC 小时 YYYY-MM-DDTHH
    endpoint TEXT NOT NULL,
    hits     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, hour, endpoint)
);

-- 谱面维度摊平：由 df_music 的 ds/levels/cids 三个位置数组派生，写入时整表重建
CREATE TABLE IF NOT EXISTS df_chart (
    song_id     INTEGER NOT NULL,
    seq         INTEGER NOT NULL,         -- 0..4 = basic/advanced/expert/master/remaster
    difficulty  TEXT NOT NULL,
    ds          REAL,                     -- 原 df_music.ds[seq]
    level_label TEXT,                     -- 原 df_music.levels[seq]
    chart_id    INTEGER,                  -- 原 df_music.cids[seq]（水鱼全局谱面 id）
    fetched_at  TEXT,
    PRIMARY KEY (song_id, seq)
);

-- 谱面级直连：主库 sheets.id -> 水鱼 song_id，linked_by 标出这条连接怎么来的
CREATE TABLE IF NOT EXISTS df_chart_link (
    sheet_id    TEXT PRIMARY KEY,
    df_song_id  INTEGER,
    df_type     TEXT,                     -- SD / DX
    linked_by   TEXT NOT NULL,            -- internal_id | title | none
    fetched_at  TEXT,
    CHECK (linked_by IN ('internal_id','title','none'))
);
CREATE INDEX IF NOT EXISTS idx_df_link_song ON df_chart_link(df_song_id);
"""

# 端点地址会写进每行的 `source_url`，是数据可追溯的一部分；换接口前先确认线上没换。
SOURCE = {
    "music": "https://www.diving-fish.com/api/maimaidxprober/music_data",
    "chart_stats": "https://www.diving-fish.com/api/maimaidxprober/chart_stats",
    "rating_ranking": "https://www.diving-fish.com/api/maimaidxprober/rating_ranking",
    "chunithm_music": "https://www.diving-fish.com/api/chunithmprober/music_data",
}


def _now() -> str:
    # 本地时区、秒精度：同一秒内写两次要落在同一条上，微秒会让它们变成两条。
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


def _day_hour() -> tuple[str, str]:
    # 配额按 **UTC** 自然日/小时记账：水鱼的限额窗口是 UTC 的，
    # 用本地时间会在夏令时或跨时区部署时提前/推迟重置。
    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%dT%H")


def init_schema(conn: sqlite3.Connection) -> None:
    """建表 + 幂等迁移。每个写入函数开头都会调一次，省得调用方忘了先初始化。

    `CREATE ... IF NOT EXISTS` 与 `_migrate_snapshot_subject` 都是幂等的，重复调用没有副作用。
    """
    conn.executescript(SCHEMA)
    _migrate_snapshot_subject(conn)
    conn.commit()


#: 老库升级：`df_player_snapshot` 早期没有 subject 列。
_SNAPSHOT_SUBJECT_DDL = (
    "ALTER TABLE df_player_snapshot ADD COLUMN subject TEXT NOT NULL DEFAULT ''"
)
_SNAPSHOT_SUBJECT_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_df_snapshot_subject "
    "ON df_player_snapshot(subject, fetched_at DESC)"
)


def _migrate_snapshot_subject(conn: sqlite3.Connection) -> None:
    """幂等迁移：补 subject 列 + 索引。已有该列时只补索引。"""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(df_player_snapshot)")}
    if "subject" not in cols:
        conn.execute(_SNAPSHOT_SUBJECT_DDL)
    conn.execute(_SNAPSHOT_SUBJECT_INDEX)


def mask_qq(qq: str | None) -> str:
    """脱敏 QQ：留前 2 后 2，长度不超过 4 位时全遮。

    只为了人眼能对上「是不是这个号」，不参与任何匹配 —— 所以没必要留更多位。
    """
    qq = (qq or "").strip()
    if not qq:
        return ""
    return f"{qq[:2]}****{qq[-2:]}" if len(qq) > 4 else "****"


# --------------------------------------------------------------------------- 公开数据


def upsert_music(conn: sqlite3.Connection, songs: Iterable[Mapping[str, Any]], *, fetched_at: str | None = None) -> int:
    """全量 upsert；源里消失的曲目不删（保留历史，由 `diff_music` 报差异）。

    `df_music` 的 `ds` / `levels` / `cids` 是三个**同序位置数组**，所以每次写完都要
    重建 `df_chart`：分部更新会让「数组」与「摊平表」出现不一致的窗口。
    返回写入行数（含未变化的行）。
    """
    init_schema(conn)
    ts = fetched_at or _now()
    rows = []
    for song in songs:
        basic = song.get("basic_info") or {}
        rows.append(
            (
                int(song.get("id", 0)),
                str(song.get("type", "")),
                str(song.get("title", "")),
                basic.get("artist"),
                basic.get("genre"),
                basic.get("bpm"),
                basic.get("from"),
                1 if basic.get("is_new") else 0,
                json.dumps(song.get("ds") or [], ensure_ascii=False),
                json.dumps(song.get("level") or [], ensure_ascii=False),
                json.dumps(song.get("cids") or [], ensure_ascii=False),
                json.dumps(song.get("charts") or [], ensure_ascii=False),
                json.dumps(song, ensure_ascii=False),
                SOURCE["music"],
                ts,
            )
        )
    conn.executemany(
        """INSERT INTO df_music (song_id, type, title, artist, genre, bpm, version, is_new,
                                ds, levels, cids, charts, raw, source_url, fetched_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(song_id, type) DO UPDATE SET
             title=excluded.title, artist=excluded.artist, genre=excluded.genre, bpm=excluded.bpm,
             version=excluded.version, is_new=excluded.is_new, ds=excluded.ds, levels=excluded.levels,
             cids=excluded.cids, charts=excluded.charts, raw=excluded.raw,
             source_url=excluded.source_url, fetched_at=excluded.fetched_at""",
        rows,
    )
    _rebuild_df_chart(conn, ts)
    conn.commit()
    return len(rows)


def _rebuild_df_chart(conn: sqlite3.Connection, fetched_at: str) -> None:
    """把 `df_music` 的 ds/levels/cids 三个位置数组摊平成 `df_chart` 行。

    以 `df_music` 为准整表重建（不另存一份真值），因此不存在两边不一致的窗口。
    """
    conn.execute("DELETE FROM df_chart")
    conn.execute(
        """INSERT INTO df_chart (song_id, seq, difficulty, ds, level_label, chart_id, fetched_at)
           SELECT m.song_id,
                  CAST(j.key AS INTEGER),
                  CASE CAST(j.key AS INTEGER)
                       WHEN 0 THEN 'basic' WHEN 1 THEN 'advanced' WHEN 2 THEN 'expert'
                       WHEN 3 THEN 'master' WHEN 4 THEN 'remaster' END,
                  CAST(j.value AS REAL),
                  CASE WHEN m.levels IS NULL THEN NULL
                       ELSE json_extract(m.levels, '$[' || CAST(j.key AS INTEGER) || ']') END,
                  CASE WHEN m.cids IS NULL THEN NULL
                       ELSE CAST(json_extract(m.cids, '$[' || CAST(j.key AS INTEGER) || ']') AS INTEGER) END,
                  ?
           FROM df_music m, json_each(m.ds) j
           WHERE m.ds IS NOT NULL AND json_valid(m.ds)
             AND CAST(j.key AS INTEGER) BETWEEN 0 AND 4""",
        (fetched_at,),
    )


def upsert_chart_stats(conn: sqlite3.Connection, payload: Mapping[str, Any], *, fetched_at: str | None = None) -> tuple[int, int]:
    """写入两张表，返回 `(谱面统计行数, 等级维度行数)`。

    `charts` 是 `{song_id: [每难度一项]}`，数组下标就是难度序号（源里没有 level_index）；
    `diff_data` 是等级维度的汇总，键是 "13+" 这类标签。
    两份都是 upsert，重跑同一份 payload 结果不变。
    """
    init_schema(conn)
    ts = fetched_at or _now()
    rows = []
    for song_id, stats in (payload.get("charts") or {}).items():
        for seq, item in enumerate(stats or []):
            rows.append(
                (
                    int(song_id),
                    seq,
                    str(item.get("diff", "")),
                    int(item.get("cnt") or 0),
                    item.get("fit_diff"),
                    item.get("avg"),
                    item.get("avg_dx"),
                    item.get("std_dev"),
                    json.dumps(item.get("dist") or [], ensure_ascii=False),
                    json.dumps(item.get("fc_dist") or [], ensure_ascii=False),
                    SOURCE["chart_stats"],
                    ts,
                )
            )
    conn.executemany(
        """INSERT INTO df_chart_stat (song_id, seq, level_label, cnt, fit_diff, avg, avg_dx, std_dev,
                                     dist, fc_dist, source_url, fetched_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(song_id, seq) DO UPDATE SET
             level_label=excluded.level_label, cnt=excluded.cnt, fit_diff=excluded.fit_diff,
             avg=excluded.avg, avg_dx=excluded.avg_dx, std_dev=excluded.std_dev,
             dist=excluded.dist, fc_dist=excluded.fc_dist,
             source_url=excluded.source_url, fetched_at=excluded.fetched_at""",
        rows,
    )
    diff_rows = []
    for label, data in (payload.get("diff_data") or {}).items():
        diff_rows.append(
            (
                str(label),
                data.get("achievements"),
                json.dumps(data.get("dist") or [], ensure_ascii=False),
                SOURCE["chart_stats"],
                ts,
            )
        )
    conn.executemany(
        """INSERT INTO df_diff_data (level_label, achievements, dist, source_url, fetched_at)
           VALUES (?,?,?,?,?)
           ON CONFLICT(level_label) DO UPDATE SET
             achievements=excluded.achievements, dist=excluded.dist,
             source_url=excluded.source_url, fetched_at=excluded.fetched_at""",
        diff_rows,
    )
    conn.commit()
    return len(rows), len(diff_rows)


def replace_ranking(conn: sqlite3.Connection, rows: Iterable[Mapping[str, Any]], *, fetched_at: str | None = None) -> int:
    """公开 rating 榜：整表替换（源无分页、无 etag）。"""
    init_schema(conn)
    ts = fetched_at or _now()
    data = [(str(r.get("username", "")), int(r.get("ra") or 0), ts) for r in rows]
    conn.execute("DELETE FROM df_rating_ranking")
    conn.executemany("INSERT OR REPLACE INTO df_rating_ranking (username, ra, fetched_at) VALUES (?,?,?)", data)
    conn.commit()
    return len(data)


def set_snapshot_meta(
    conn: sqlite3.Connection,
    key: str,
    *,
    etag: str = "",
    payload: Any = None,
    row_count: int = 0,
    fetched_at: str | None = None,
) -> None:
    """记一次快照的元信息（etag / 内容摘要 / 行数）。

    `payload` 的 sha256 是「源到底变没变」的兜底判据：etag 在部分端点上不可信，
    摘要变了才说明内容真变了。`sort_keys=True` 保证同一份内容不论键序都得到同一个摘要。
    payload 为 None 时摘要写 NULL，表示「这次没算」。
    """
    init_schema(conn)
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest() if payload is not None else None
    conn.execute(
        """INSERT INTO df_snapshot_meta (key, etag, sha256, row_count, fetched_at, source_url)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(key) DO UPDATE SET
             etag=excluded.etag, sha256=excluded.sha256, row_count=excluded.row_count,
             fetched_at=excluded.fetched_at, source_url=excluded.source_url""",
        (key, etag, digest, row_count, fetched_at or _now(), SOURCE.get(key, "")),
    )
    conn.commit()


def get_snapshot_meta(conn: sqlite3.Connection, key: str) -> dict[str, Any] | None:
    """取某类快照的元信息；从没同步过时返回 None。"""
    init_schema(conn)
    row = conn.execute("SELECT * FROM df_snapshot_meta WHERE key = ?", (key,)).fetchone()
    return dict(row) if row else None


# --------------------------------------------------------------------------- 用户数据


def upsert_player(conn: sqlite3.Connection, username: str, profile: Mapping[str, Any], *, fetched_at: str | None = None) -> None:
    """写授权用户资料。

    隐私上只做两件事：`bind_qq` / `qq_channel_uid` 从原始 JSON 里剔掉（否则整串 QQ 会
    沉进 `raw` 列，等于绕开了「只存脱敏」的约定），`bind_qq` 单独脱敏后存 `bind_qq_masked`。
    """
    init_schema(conn)
    ts = fetched_at or _now()
    # 隐私：QQ / 频道 ID 只留脱敏列，原样 JSON 里剔掉（避免整串 QQ 沉进 raw）
    safe = {k: v for k, v in profile.items() if k not in {"bind_qq", "qq_channel_uid"}}
    conn.execute(
        """INSERT INTO df_player (username, nickname, rating, additional_rating, plate, mask, privacy,
                                 bind_qq_masked, raw, source_url, fetched_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(username) DO UPDATE SET
             nickname=excluded.nickname, rating=excluded.rating, additional_rating=excluded.additional_rating,
             plate=excluded.plate, mask=excluded.mask, privacy=excluded.privacy,
             bind_qq_masked=excluded.bind_qq_masked, raw=excluded.raw,
             source_url=excluded.source_url, fetched_at=excluded.fetched_at""",
        (
            username,
            profile.get("nickname"),
            profile.get("rating"),
            profile.get("additional_rating"),
            profile.get("plate"),
            1 if profile.get("mask") else 0,
            1 if profile.get("privacy") else 0,
            mask_qq(profile.get("bind_qq")),
            json.dumps(safe, ensure_ascii=False),
            SOURCE["music"].replace("/music_data", "/player/profile"),
            ts,
        ),
    )
    conn.commit()


def add_player_snapshot(
    conn: sqlite3.Connection,
    username: str,
    payload: Mapping[str, Any],
    *,
    subject: str = "",
    filters: Mapping[str, Any] | None = None,
    fetched_at: str | None = None,
) -> str:
    """追加一条成绩快照（同秒重复写入会覆盖同一条，不影响历史）。

    Args:
        subject: 成绩归属主体。**必须与读路径传入的 subject 一致**，否则读不到。
            传 '' 只用于历史兼容/测试夹具，会落成「未标注」行。
    """
    init_schema(conn)
    ts = fetched_at or _now()
    records = payload.get("records") or []
    conn.execute(
        """INSERT OR REPLACE INTO df_player_snapshot
             (username, fetched_at, rating, record_count, filters, payload, source_url, subject)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            username,
            ts,
            int(payload.get("rating") or 0),
            len(records) if isinstance(records, list) else 0,
            json.dumps(dict(filters or {}), ensure_ascii=False),
            json.dumps(payload, ensure_ascii=False),
            SOURCE["music"].replace("/music_data", "/player/records"),
            str(subject or ""),
        ),
    )
    conn.commit()
    return ts


def backfill_snapshot_subject(conn: sqlite3.Connection, subject: str) -> int:
    """把「未标注」的旧快照回填成本人 subject。

    只在**全库只有一个 owner** 时动手：
    - 多 owner 的库绝不动（否则等于替别人认领成绩）；
    - 已有部分行打了 subject 的库也不动（避免覆盖他人标注）；
    - 幂等：已回填过则返回 0。

    返回回填行数。
    """
    init_schema(conn)
    subject = str(subject or "").strip()
    if not subject:
        return 0
    owners = conn.execute("SELECT DISTINCT username FROM df_player_snapshot").fetchall()
    if len(owners) != 1:
        return 0
    marked = conn.execute(
        "SELECT COUNT(*) FROM df_player_snapshot WHERE subject != ''"
    ).fetchone()[0]
    if marked:
        return 0
    cur = conn.execute(
        "UPDATE df_player_snapshot SET subject = ? WHERE subject = ''", (subject,)
    )
    conn.commit()
    return int(cur.rowcount or 0)


def latest_player_snapshot(conn: sqlite3.Connection, subject: str = "") -> sqlite3.Row | None:
    """按主体取最新一条成绩快照；**永不跨用户**。

    规则：
    1. `subject` 命中 → 返回该主体最新一条；
    2. `subject` 未命中时，只允许回退到「未标注」的历史行，且**全库必须只有一个 owner**；
    3. 其他情况一律返回 None（宁可说「没同步」，也不串号）。
    """
    init_schema(conn)
    subject = str(subject or "")
    if subject:
        row = conn.execute(
            "SELECT * FROM df_player_snapshot WHERE subject = ? ORDER BY fetched_at DESC LIMIT 1",
            (subject,),
        ).fetchone()
        if row is not None:
            return row
    older = conn.execute(
        "SELECT * FROM df_player_snapshot WHERE subject = '' ORDER BY fetched_at DESC LIMIT 1"
    ).fetchone()
    if older is None:
        return None
    owners = conn.execute("SELECT DISTINCT username FROM df_player_snapshot").fetchall()
    if len(owners) != 1:
        return None
    return older


def snapshot_summary(conn: sqlite3.Connection, subject: str = "") -> dict[str, Any]:
    """成绩快照的一句话摘要：有没有、什么时候同步的、总分多少。

    为什么要单独一个函数：「绑定」（`bindings` 表）与「成绩快照」（`df_player_snapshot`）
    是两件事——只跑过 `scripts/df_sync.py` 的人没有 bindings 行，但「我的 B50」照样可用。
    `GET /status` 与 `miruku status` 都调这里，两个入口不会各说一套。
    """
    row = latest_player_snapshot(conn, subject)
    if row is None:
        return {"available": False, "fetched_at": "", "rating": None, "record_count": 0}
    return {
        "available": True,
        "fetched_at": str(row["fetched_at"] or ""),
        "rating": int(row["rating"]) if row["rating"] is not None else None,
        "record_count": int(row["record_count"] or 0),
    }


def log_token(conn: sqlite3.Connection, subject: str, *, token_fp: str, scope: str, expires_at: float, mode: str) -> None:
    """记一条令牌元信息：指纹、scope、过期时间、模式。明文不在库里。

    按 `subject` 覆盖：同一主体只留最近一次授权的记录，旧 scope 不该继续生效。
    """
    init_schema(conn)
    conn.execute(
        """INSERT OR REPLACE INTO df_token (subject, token_fp, scope, expires_at, mode, updated_at)
           VALUES (?,?,?,?,?,?)""",
        (subject, token_fp, scope, expires_at, mode, _now()),
    )
    conn.commit()


def log_quota(conn: sqlite3.Connection, endpoint: str, *, hits: int = 1) -> None:
    """按 UTC 小时累计某端点的调用次数，用来在触发 429 前自己先停。

    累加而不是覆盖：同一个小时里会有多次调用，覆盖等于把前面的记录抹掉。
    """
    init_schema(conn)
    day, hour = _day_hour()
    conn.execute(
        """INSERT INTO df_quota_log (day, hour, endpoint, hits) VALUES (?,?,?,?)
           ON CONFLICT(day, hour, endpoint) DO UPDATE SET hits = hits + excluded.hits""",
        (day, hour, endpoint, hits),
    )
    conn.commit()


def quota_today(conn: sqlite3.Connection) -> dict[str, int]:
    """UTC 当日各端点的累计调用次数；跨 UTC 零点自动归零。

    只统计当天：水鱼的限额窗口按自然日重置，看历史总数没有意义。
    """
    init_schema(conn)
    day, _ = _day_hour()
    rows = conn.execute("SELECT endpoint, SUM(hits) AS n FROM df_quota_log WHERE day = ? GROUP BY endpoint", (day,)).fetchall()
    return {r["endpoint"]: int(r["n"]) for r in rows}


# --------------------------------------------------------------------------- 差异比对


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """各 `df_*` 表的行数。

    表不存在记 `-1`，不是 0：`-1` 表示「这张表根本没有」，0 表示「有表但空」。
    两者在排查「为什么降级了」时是完全不同的结论。
    """
    init_schema(conn)
    tables = ["df_music", "df_chart_stat", "df_diff_data", "df_rating_ranking", "df_player", "df_player_snapshot", "df_token", "df_quota_log"]
    out = {}
    for table in tables:
        try:
            out[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        except sqlite3.Error:
            out[table] = -1
    return out


def diff_music(conn: sqlite3.Connection, songs: Sequence[Mapping[str, Any]]) -> dict[str, list[str]]:
    """与源逐 id 比对：`missing` = 源有库无，`extra` = 库有源无。

    `missing` / `extra` 两个列表各截前 50 条，`n_missing` / `n_extra` 才是全量计数 ——
    排查时看计数判断严重程度，看样例定位具体是哪几首。
    """
    init_schema(conn)
    source = {f"{int(s.get('id', 0))}:{s.get('type', '')}" for s in songs}
    local = {f"{r['song_id']}:{r['type']}" for r in conn.execute("SELECT song_id, type FROM df_music")}
    return {"missing": sorted(source - local)[:50], "extra": sorted(local - source)[:50],
            "n_missing": len(source - local), "n_extra": len(local - source)}
