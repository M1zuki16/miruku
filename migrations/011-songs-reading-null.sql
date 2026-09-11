-- migrations/011-songs-reading-null.sql
-- 目的：songs.reading 的「源无此字段」从空串统一成 NULL（D17 改判：用户 2026-12-07 授权做值归一）
-- 热点：H15（空串/NULL 混用：同一种“无”只能有一种表示）
-- 前置 user_version = 10
-- 守恒：总行数不变；NULL 数 == 迁移前「空串数 + NULL 数」；空串归零
-- user_version: 11

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'empty', COUNT(*) FROM songs WHERE reading = '';
INSERT INTO _before SELECT 'nulls', COUNT(*) FROM songs WHERE reading IS NULL;
INSERT INTO _before SELECT 'rows', COUNT(*) FROM songs;

UPDATE songs SET reading = NULL WHERE reading = '';

INSERT INTO _assert SELECT COUNT(*) = 0 FROM songs WHERE reading = '';
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM songs WHERE reading IS NULL)
                    = (SELECT n FROM _before WHERE k = 'empty') + (SELECT n FROM _before WHERE k = 'nulls');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM songs) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 11;
COMMIT;

-- [DOWN]
-- down：把 NULL 还原成空串（迁移前全部“无 reading”都是空串，故这是可逆的）
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'nulls', COUNT(*) FROM songs WHERE reading IS NULL;
INSERT INTO _before SELECT 'rows', COUNT(*) FROM songs;
UPDATE songs SET reading = '' WHERE reading IS NULL;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM songs WHERE reading IS NULL;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM songs WHERE reading = '') = (SELECT n FROM _before WHERE k = 'nulls');
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM songs) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 10;
COMMIT;
