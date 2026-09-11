-- migrations/012-tag-sheets-unique.sql
-- 目的：tag_sheets 补 UNIQUE(song_id, sheet_id, tag_id)（原提案 M005，用户 2026-12-07 授权执行）
-- 热点：H7（关系可声明：重复行无人拦）
-- 前置 user_version = 11
-- 守恒：行数不变（迁移前实测重复组 0）；索引 idx_tag_sheets_sheet 重建
-- user_version: 12

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM tag_sheets;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM (SELECT 1 FROM tag_sheets GROUP BY song_id, sheet_id, tag_id HAVING COUNT(*) > 1);

DROP TABLE IF EXISTS _tag_sheets_new;
CREATE TABLE _tag_sheets_new (
    song_id    TEXT,
    sheet_id   TEXT,
    sheet_type TEXT,
    difficulty TEXT,
    tag_id     TEXT,
    UNIQUE (song_id, sheet_id, tag_id)
);
INSERT INTO _tag_sheets_new (song_id, sheet_id, sheet_type, difficulty, tag_id)
SELECT song_id, sheet_id, sheet_type, difficulty, tag_id FROM tag_sheets;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _tag_sheets_new) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE tag_sheets;
ALTER TABLE _tag_sheets_new RENAME TO tag_sheets;
CREATE INDEX IF NOT EXISTS idx_tag_sheets_sheet ON tag_sheets(sheet_id);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 12;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'rows', COUNT(*) FROM tag_sheets;
DROP TABLE IF EXISTS _tag_sheets_old;
CREATE TABLE _tag_sheets_old (
    song_id    TEXT,
    sheet_id   TEXT,
    sheet_type TEXT,
    difficulty TEXT,
    tag_id     TEXT
);
INSERT INTO _tag_sheets_old (song_id, sheet_id, sheet_type, difficulty, tag_id)
SELECT song_id, sheet_id, sheet_type, difficulty, tag_id FROM tag_sheets;
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM _tag_sheets_old) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE tag_sheets;
ALTER TABLE _tag_sheets_old RENAME TO tag_sheets;
CREATE INDEX IF NOT EXISTS idx_tag_sheets_sheet ON tag_sheets(sheet_id);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 11;
COMMIT;
