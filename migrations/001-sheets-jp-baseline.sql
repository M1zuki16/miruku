-- migrations/001-sheets-jp-baseline.sql
-- 目的：sheets.internal_level → jp_baseline_level（D1/H1）；补 4 条值域 CHECK（H9/H15）；新增视图 v_standard_sheets（D4）
-- 热点：H1 H9 H15
-- 前置 user_version = 0
-- 影响：sheets 表结构 + 4 个索引 + 1 个视图
-- 守恒：行数/定数最大值/物量 NULL 数/宴谱数 必须与迁移前逐项相等（断言行在下方）
-- user_version: 1

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM sheets;
INSERT INTO _before SELECT 'max_lv', MAX(internal_level) FROM sheets;
INSERT INTO _before SELECT 'note_null', SUM(note_count IS NULL) FROM sheets;
INSERT INTO _before SELECT 'special', SUM(is_special) FROM sheets;

INSERT INTO _assert SELECT COUNT(*) = 1 FROM pragma_table_info('sheets') WHERE name = 'internal_level';
INSERT INTO _assert SELECT COUNT(*) = 0 FROM pragma_table_info('sheets') WHERE name = 'jp_baseline_level';
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sheets WHERE server_ids IS NULL OR is_special IS NULL;

DROP TABLE IF EXISTS _sheets_new;
CREATE TABLE _sheets_new (
    id                TEXT PRIMARY KEY,
    song_id           TEXT NOT NULL,
    type              TEXT NOT NULL,
    difficulty        TEXT NOT NULL,
    level             TEXT,
    jp_baseline_level REAL,
    note_count        INTEGER,
    note_designer     TEXT,
    version           TEXT,
    release_date      TEXT,
    server_ids        TEXT NOT NULL DEFAULT '',
    is_special        INTEGER NOT NULL DEFAULT 0,
    internal_id       INTEGER,
    CHECK (type IN ('std','dx','utage','utage2p')),
    CHECK (is_special IN (0,1)),
    CHECK (jp_baseline_level IS NULL OR (jp_baseline_level >= 0 AND jp_baseline_level <= 15.0)),
    CHECK (note_count IS NULL OR note_count >= 0)
);

INSERT INTO _sheets_new (id, song_id, type, difficulty, level, jp_baseline_level, note_count,
                         note_designer, version, release_date, server_ids, is_special, internal_id)
SELECT id, song_id, type, difficulty, level, internal_level, note_count,
       note_designer, version, release_date, server_ids, is_special, internal_id
FROM sheets;

INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _sheets_new) = (SELECT n FROM _before WHERE k = 'rows');
INSERT INTO _assert SELECT (SELECT MAX(jp_baseline_level) FROM _sheets_new) IS (SELECT n FROM _before WHERE k = 'max_lv');
INSERT INTO _assert SELECT (SELECT SUM(note_count IS NULL) FROM _sheets_new) IS (SELECT n FROM _before WHERE k = 'note_null');
INSERT INTO _assert SELECT (SELECT SUM(is_special) FROM _sheets_new) IS (SELECT n FROM _before WHERE k = 'special');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM (
    SELECT id, song_id, type, difficulty, level, internal_level, note_count, note_designer,
           version, release_date, server_ids, is_special, internal_id FROM sheets
    EXCEPT
    SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count, note_designer,
           version, release_date, server_ids, is_special, internal_id FROM _sheets_new
);
INSERT INTO _assert SELECT COUNT(*) = 0 FROM (
    SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count, note_designer,
           version, release_date, server_ids, is_special, internal_id FROM _sheets_new
    EXCEPT
    SELECT id, song_id, type, difficulty, level, internal_level, note_count, note_designer,
           version, release_date, server_ids, is_special, internal_id FROM sheets
);

DROP TABLE sheets;
ALTER TABLE _sheets_new RENAME TO sheets;

CREATE INDEX IF NOT EXISTS idx_sheets_song ON sheets(song_id);
CREATE INDEX IF NOT EXISTS idx_sheets_level ON sheets(jp_baseline_level);
CREATE INDEX IF NOT EXISTS idx_sheets_version ON sheets(version);
CREATE INDEX IF NOT EXISTS idx_sheets_dfid ON sheets(internal_id);

DROP VIEW IF EXISTS v_standard_sheets;
CREATE VIEW v_standard_sheets AS
SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count,
       note_designer, version, release_date, server_ids, is_special, internal_id
FROM sheets
WHERE is_special = 0
  AND difficulty IN ('basic','advanced','expert','master','remaster');

DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 1;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM sheets;
INSERT INTO _before SELECT 'max_lv', MAX(jp_baseline_level) FROM sheets;
INSERT INTO _assert SELECT COUNT(*) = 1 FROM pragma_table_info('sheets') WHERE name = 'jp_baseline_level';

DROP VIEW IF EXISTS v_standard_sheets;
DROP TABLE IF EXISTS _sheets_old;
CREATE TABLE _sheets_old (
    id             TEXT PRIMARY KEY,
    song_id        TEXT NOT NULL,
    type           TEXT NOT NULL,
    difficulty     TEXT NOT NULL,
    level          TEXT,
    internal_level REAL,
    note_count     INTEGER,
    note_designer  TEXT,
    version        TEXT,
    release_date   TEXT,
    server_ids     TEXT,
    is_special     INTEGER DEFAULT 0,
    internal_id    INTEGER
);
INSERT INTO _sheets_old SELECT id, song_id, type, difficulty, level, jp_baseline_level, note_count,
    note_designer, version, release_date, server_ids, is_special, internal_id FROM sheets;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _sheets_old) = (SELECT n FROM _before WHERE k = 'rows');
INSERT INTO _assert SELECT (SELECT MAX(internal_level) FROM _sheets_old) IS (SELECT n FROM _before WHERE k = 'max_lv');
DROP TABLE sheets;
ALTER TABLE _sheets_old RENAME TO sheets;
CREATE INDEX IF NOT EXISTS idx_sheets_song ON sheets(song_id);
CREATE INDEX IF NOT EXISTS idx_sheets_level ON sheets(internal_level);
CREATE INDEX IF NOT EXISTS idx_sheets_version ON sheets(version);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 0;
COMMIT;
