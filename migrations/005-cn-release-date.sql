-- migrations/005-cn-release-date.sql
-- 目的：cn_songs 增加 cn_release_date（D16/H14）。源数据没有国服上线日，本列为空，禁止推算
-- 热点：H14
-- 前置 user_version = 4
-- 影响：cn_songs + 1 列（值全 NULL）
-- user_version: 5

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM cn_songs;
INSERT INTO _assert SELECT COUNT(*) = 2 FROM pragma_table_info('cn_songs');

ALTER TABLE cn_songs ADD COLUMN cn_release_date TEXT;

INSERT INTO _assert SELECT COUNT(*) = 3 FROM pragma_table_info('cn_songs');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM cn_songs) = (SELECT n FROM _before WHERE k = 'rows');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM cn_songs WHERE cn_release_date IS NOT NULL;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 5;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM cn_songs;
INSERT INTO _assert SELECT COUNT(*) = 3 FROM pragma_table_info('cn_songs');
ALTER TABLE cn_songs DROP COLUMN cn_release_date;
INSERT INTO _assert SELECT COUNT(*) = 2 FROM pragma_table_info('cn_songs');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM cn_songs) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 4;
COMMIT;
