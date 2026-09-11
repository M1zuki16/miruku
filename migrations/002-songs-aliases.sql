-- migrations/002-songs-aliases.sql
-- 目的：songs.version → debut_version（D14/H13）；aliases 加 source/added_at 并内置 UNIQUE（D15/H8/H10）
-- 热点：H13 H8 H10
-- 前置 user_version = 1
-- 说明：本迁移只建列；source/added_at 的值由 Phase 4 的 load_alias_corpus 从 data/aliases/aliases.csv 回填（迁移后为 NULL 属预期）
-- 影响：songs 一列改名；aliases 重建（3 索引 → 1 唯一约束 + 2 索引）
-- user_version: 2

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'songs', COUNT(*) FROM songs;
INSERT INTO _before SELECT 'aliases', COUNT(*) FROM aliases;
INSERT INTO _before SELECT 'pairs', COUNT(*) FROM (SELECT song_id, name FROM aliases GROUP BY song_id, name);

INSERT INTO _assert SELECT COUNT(*) = 1 FROM pragma_table_info('songs') WHERE name = 'version';
INSERT INTO _assert SELECT COUNT(*) = 2 FROM pragma_table_info('aliases');

ALTER TABLE songs RENAME COLUMN version TO debut_version;

DROP TABLE IF EXISTS _aliases_new;
CREATE TABLE _aliases_new (
    song_id  TEXT NOT NULL,
    name     TEXT NOT NULL,
    source   TEXT,
    added_at TEXT,
    UNIQUE (song_id, name)
);
INSERT INTO _aliases_new (song_id, name) SELECT song_id, name FROM aliases;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _aliases_new) = (SELECT n FROM _before WHERE k = 'aliases');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM songs) = (SELECT n FROM _before WHERE k = 'songs');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM (SELECT song_id, name FROM aliases EXCEPT SELECT song_id, name FROM _aliases_new);
DROP TABLE aliases;
ALTER TABLE _aliases_new RENAME TO aliases;
CREATE INDEX IF NOT EXISTS idx_aliases_name ON aliases(name);
CREATE INDEX IF NOT EXISTS idx_aliases_song ON aliases(song_id);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 2;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'aliases', COUNT(*) FROM aliases;
INSERT INTO _assert SELECT COUNT(*) = 4 FROM pragma_table_info('aliases');

ALTER TABLE songs RENAME COLUMN debut_version TO version;

DROP TABLE IF EXISTS _aliases_old;
CREATE TABLE _aliases_old (song_id TEXT NOT NULL, name TEXT NOT NULL);
INSERT INTO _aliases_old SELECT song_id, name FROM aliases;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _aliases_old) = (SELECT n FROM _before WHERE k = 'aliases');
DROP TABLE aliases;
ALTER TABLE _aliases_old RENAME TO aliases;
CREATE INDEX IF NOT EXISTS idx_aliases_name ON aliases(name);
CREATE INDEX IF NOT EXISTS idx_aliases_song ON aliases(song_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_aliases_unique ON aliases(song_id, name);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 1;
COMMIT;
