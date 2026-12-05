"""迁移：连跑两次 up 是 no-op，up→down→up 完全还原，down 到 0 回到迁移前形状。

不依赖 `data/miruku.db`；结构比较只看语义（列、索引、视图），不比 SQL 原文。
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_runner():
    """按路径加载迁移脚本，脚本不在包内。"""
    path = ROOT / "scripts" / "migrate.py"
    spec = importlib.util.spec_from_file_location("miruku_migrate", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


migrate = _load_runner()

OLD_SCHEMA = """
CREATE TABLE versions (version TEXT PRIMARY KEY, abbr TEXT, release_date TEXT NOT NULL);
CREATE TABLE songs (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, artist TEXT, category TEXT, bpm REAL,
    version TEXT, is_new INTEGER, is_locked INTEGER, reading TEXT
);
CREATE TABLE sheets (
    id TEXT PRIMARY KEY, song_id TEXT NOT NULL, type TEXT NOT NULL, difficulty TEXT NOT NULL,
    level TEXT, internal_level REAL, note_count INTEGER, note_designer TEXT, version TEXT,
    release_date TEXT, server_ids TEXT, is_special INTEGER DEFAULT 0, internal_id INTEGER
);
CREATE INDEX idx_sheets_song ON sheets(song_id);
CREATE INDEX idx_sheets_level ON sheets(internal_level);
CREATE INDEX idx_sheets_version ON sheets(version);
CREATE TABLE cn_songs (song_id TEXT PRIMARY KEY, cn_version TEXT NOT NULL);
CREATE TABLE aliases (song_id TEXT NOT NULL, name TEXT NOT NULL);
CREATE INDEX idx_aliases_name ON aliases(name);
CREATE INDEX idx_aliases_song ON aliases(song_id);
CREATE UNIQUE INDEX idx_aliases_unique ON aliases(song_id, name);
CREATE TABLE tags (id TEXT PRIMARY KEY, name TEXT, description TEXT, group_id TEXT);
CREATE TABLE tag_sheets (song_id TEXT, sheet_id TEXT, sheet_type TEXT, difficulty TEXT, tag_id TEXT);
CREATE INDEX idx_tag_sheets_sheet ON tag_sheets(sheet_id);
CREATE TABLE sheet_server_release (
    sheet_id TEXT NOT NULL, server TEXT NOT NULL, release_date TEXT,
    source TEXT, source_url TEXT, fetched_at TEXT,
    PRIMARY KEY (sheet_id, server),
    CHECK (server IN ('jp','intl','usa','cn')),
    CHECK (release_date IS NULL OR release_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);
CREATE INDEX idx_server_release_server ON sheet_server_release(server);
CREATE TABLE df_music (
    song_id INTEGER NOT NULL, type TEXT NOT NULL, title TEXT NOT NULL, artist TEXT, genre TEXT,
    bpm INTEGER, version TEXT, is_new INTEGER, ds TEXT, levels TEXT, cids TEXT, charts TEXT,
    raw TEXT, source_url TEXT, fetched_at TEXT, PRIMARY KEY (song_id, type)
);
CREATE TABLE bindings (
    user_key TEXT PRIMARY KEY, platform TEXT NOT NULL, qq TEXT, token_fp TEXT,
    created_at TEXT NOT NULL, last_sync_at TEXT, last_rating INTEGER, note TEXT
);
"""

#: df_music 的 ds/levels/cids 长度分别 2 与 3 → df_chart 期望 5 行
FIXTURE = """
INSERT INTO versions VALUES ('maimai','初代','2012-07-11');
INSERT INTO songs (id, title, artist, version, reading) VALUES
    ('dsng_a','Song A','x','maimai',''),
    ('dsng_b','Song B','y','GreeN','b');
INSERT INTO sheets (id, song_id, type, difficulty, level, internal_level, note_count,
                    note_designer, version, release_date, server_ids, is_special, internal_id) VALUES
    ('dsht_1','dsng_a','std','master','7',7.0,100,'-','maimai','2012-07-11','jp;cn',0,615),
    ('dsht_2','dsng_a','dx','master','9',9.5,NULL,'-','maimai','2012-07-11','jp',0,10615),
    ('dsht_3','dsng_b','dx','expert','11',11.0,200,'-','GreeN','2019-01-01','',0,999),
    ('dsht_4','dsng_b','std','basic','2',2.0,50,NULL,'GreeN','2019-01-01','jp',0,NULL),
    ('dsht_5','dsng_b','dx','basic','2?',2.0,60,'-','GreeN','2019-01-01','jp',1,615);
INSERT INTO cn_songs VALUES ('dsng_a','舞萌DX 2021');
INSERT INTO aliases (song_id, name) VALUES ('dsng_a','别名1'), ('dsng_a','别名2');
INSERT INTO tags VALUES ('t1','tag','desc','g1');
INSERT INTO tag_sheets VALUES ('dsng_a','dsht_1','std','master','t1');
INSERT INTO sheet_server_release VALUES
    ('dsht_1','jp','2012-07-11','global-releaseDate','u','2026-12-07'),
    ('dsht_1','cn','2012-07-11','global-releaseDate','u','2026-12-07');
INSERT INTO df_music (song_id, type, title, ds, levels, cids) VALUES
    (615,'SD','Song A','[3.0, 5.0]','["3","5"]','[1, 2]'),
    (10615,'DX','Song A','[7.0, 9.0, 11.0]','["7","9","11"]','[3, 4, 5]');
"""


@pytest.fixture()
def conn(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "m.db"), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(OLD_SCHEMA)
    conn.executescript(FIXTURE)
    yield conn
    conn.close()


def _fingerprint(conn: sqlite3.Connection) -> dict[tuple[str, str], object]:
    """结构指纹：表与视图的列定义，加索引的名称、唯一性与列序。

    只比语义不比 SQL 原文：ALTER TABLE RENAME 会给表名加引号，重建表也会改空白，
    那不属于结构不一致。
    """
    out: dict[tuple[str, str], object] = {}
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    for table in tables:
        cols = tuple(
            (r[1], (r[2] or "").upper(), r[3], r[4], r[5])
            for r in conn.execute(f"PRAGMA table_info('{table}')")
        )
        indexes = []
        for row in conn.execute(f"PRAGMA index_list('{table}')"):
            name, unique = row[1], row[2]
            index_cols = tuple(r[2] for r in conn.execute(f"PRAGMA index_info('{name}')"))
            indexes.append((name, unique, index_cols))
        out[("table", table)] = (cols, tuple(sorted(indexes)))
    for view in conn.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name"):
        out[("view", view[0])] = tuple(
            (r[1], (r[2] or "").upper()) for r in conn.execute(f"PRAGMA table_info('{view[0]}')")
        )
    return out


def _version(conn: sqlite3.Connection) -> int:
    """读 PRAGMA user_version。"""
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _up_all(conn: sqlite3.Connection) -> None:
    """按版本顺序逐个升级。"""
    for mig in migrate.discover():
        if _version(conn) >= mig.version:
            continue
        migrate.apply_up(conn, mig)


def _down_all(conn: sqlite3.Connection) -> None:
    """按相反顺序逐个回滚。"""
    for mig in reversed(migrate.discover()):
        if _version(conn) < mig.version:
            continue
        migrate.apply_down(conn, mig)


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    """各表行数快照，用于还原后对账。"""
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    return {t: int(conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in tables}


def test_up_reaches_target_version(conn) -> None:
    """升到版本 12：列改名、别名表列数、水鱼关联表行数、旧表改名都要到位。"""
    before = _counts(conn)
    _up_all(conn)
    assert _version(conn) == 12
    cols = [r[1] for r in conn.execute("PRAGMA table_info(sheets)")]
    assert "jp_baseline_level" in cols and "internal_level" not in cols
    assert [r[1] for r in conn.execute("PRAGMA table_info(songs)")].count("debut_version") == 1
    assert len([r[1] for r in conn.execute("PRAGMA table_info(aliases)")]) == 4
    assert len([r[1] for r in conn.execute("PRAGMA table_info(cn_songs)")]) == 3
    assert conn.execute("SELECT COUNT(*) FROM df_chart").fetchone()[0] == 5
    assert conn.execute("SELECT COUNT(*) FROM df_chart_link").fetchone()[0] == before["sheets"]
    assert conn.execute(
        "SELECT COUNT(*) FROM df_chart_link WHERE linked_by='internal_id'"
    ).fetchone()[0] == 2
    assert conn.execute(
        "SELECT COUNT(*) FROM df_chart_link WHERE linked_by='none'"
    ).fetchone()[0] == 3
    # 迁移只改结构：三张表行数必须与迁移前相同
    assert conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0] == before["sheets"]
    assert conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0] == before["aliases"]
    assert conn.execute(
        "SELECT COUNT(*) FROM sheet_server_availability"
    ).fetchone()[0] == before["sheet_server_release"]
    # 旧表名要从 sqlite_master 消失：留着旧表说明改名没做干净
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "sheet_server_release" not in names


def test_up_is_idempotent(conn) -> None:
    """连跑两次 up：结构指纹与行数不变，版本停在 12。"""
    _up_all(conn)
    first = _fingerprint(conn)
    first_counts = _counts(conn)
    # 第二次：所有版本都已应用 → 全部跳过
    _up_all(conn)
    assert _fingerprint(conn) == first
    assert _counts(conn) == first_counts
    assert _version(conn) == 12


def test_down_restores_original_shape(conn) -> None:
    """down 到 0 后结构与行数回到迁移前，对象集合完全一致。"""
    before = _fingerprint(conn)
    before_counts = _counts(conn)
    _up_all(conn)
    _down_all(conn)
    assert _version(conn) == 0
    assert _counts(conn) == before_counts
    cols = [r[1] for r in conn.execute("PRAGMA table_info(sheets)")]
    assert "internal_level" in cols and "jp_baseline_level" not in cols
    assert [r[1] for r in conn.execute("PRAGMA table_info(songs)")].count("version") == 1
    assert len([r[1] for r in conn.execute("PRAGMA table_info(aliases)")]) == 2
    after = _fingerprint(conn)
    assert set(after) == set(before), f"回滚后对象集合不一致：缺 {set(before) - set(after)}，多 {set(after) - set(before)}"
    for key, value in before.items():
        assert after[key] == value, f"回滚后结构不一致 {key}"


def test_up_down_up_roundtrip(conn) -> None:
    """up → down → up 三次切换后指纹与行数完全还原。"""
    _up_all(conn)
    first = _fingerprint(conn)
    first_counts = _counts(conn)
    _down_all(conn)
    _up_all(conn)
    assert _version(conn) == 12
    assert _fingerprint(conn) == first
    assert _counts(conn) == first_counts


def test_migrations_have_down_section() -> None:
    """每个迁移都要有 up 与 down，且 up 段自带单事务。"""
    for mig in migrate.discover():
        assert mig.up.strip(), f"{mig.path.name} 缺少 up 段"
        assert mig.down.strip(), f"{mig.path.name} 缺少 down 段"
        assert "BEGIN IMMEDIATE" in mig.up, f"{mig.path.name} up 段必须是单事务"
