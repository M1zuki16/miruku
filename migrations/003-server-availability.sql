-- migrations/003-server-availability.sql
-- 目的：sheet_server_release → sheet_server_availability + date_kind（D11/H4），让「全局日期代理」在结构上可见
-- 热点：H4
-- 前置 user_version = 2
-- 影响：1 表改名 + 1 列 + 2 索引
-- user_version: 3

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM sheet_server_release;
INSERT INTO _before SELECT 'source_n', COUNT(*) FROM sheet_server_release WHERE source = 'global-releaseDate';
INSERT INTO _assert SELECT COUNT(*) = 1 FROM sqlite_master WHERE type = 'table' AND name = 'sheet_server_release';
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name = 'sheet_server_availability';

DROP INDEX IF EXISTS idx_server_release_server;
ALTER TABLE sheet_server_release RENAME TO sheet_server_availability;
ALTER TABLE sheet_server_availability ADD COLUMN date_kind TEXT NOT NULL DEFAULT 'global_proxy'
    CHECK (date_kind IN ('global_proxy','official'));
CREATE INDEX IF NOT EXISTS idx_server_avail_server ON sheet_server_availability(server);
CREATE INDEX IF NOT EXISTS idx_server_avail_kind ON sheet_server_availability(date_kind);

INSERT INTO _assert SELECT (SELECT COUNT(*) FROM sheet_server_availability) = (SELECT n FROM _before WHERE k = 'rows');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM sheet_server_availability WHERE source = 'global-releaseDate') = (SELECT n FROM _before WHERE k = 'source_n');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sheet_server_availability WHERE date_kind <> 'global_proxy';
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 3;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM sheet_server_availability;
INSERT INTO _assert SELECT COUNT(*) = 7 FROM pragma_table_info('sheet_server_availability');

DROP INDEX IF EXISTS idx_server_avail_server;
DROP INDEX IF EXISTS idx_server_avail_kind;
DROP TABLE IF EXISTS _release_old;
CREATE TABLE _release_old (
    sheet_id     TEXT NOT NULL,
    server       TEXT NOT NULL,
    release_date TEXT,
    source       TEXT,
    source_url   TEXT,
    fetched_at   TEXT,
    PRIMARY KEY (sheet_id, server),
    CHECK (server IN ('jp','intl','usa','cn')),
    CHECK (release_date IS NULL OR release_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);
INSERT INTO _release_old SELECT sheet_id, server, release_date, source, source_url, fetched_at
    FROM sheet_server_availability;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _release_old) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE sheet_server_availability;
ALTER TABLE _release_old RENAME TO sheet_server_release;
CREATE INDEX IF NOT EXISTS idx_server_release_server ON sheet_server_release(server);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 2;
COMMIT;
