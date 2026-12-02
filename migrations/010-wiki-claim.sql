-- migrations/010-wiki-claim.sql
-- 目的：百科数值断言表 wiki_claim，conflict_with 列记冲突情况
-- 热点：H19 H18
-- 前置 user_version = 9
-- 铁律：conflict_with=mismatch 时不改任何一侧，只出冲突报告（§9.2.5）
-- 影响：1 张新表（空）+ 1 索引
-- user_version: 10

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
INSERT INTO _assert SELECT COUNT(*) = 6 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';

CREATE TABLE wiki_claim (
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
CREATE INDEX idx_wiki_claim_conflict ON wiki_claim(conflict_with);
CREATE INDEX idx_wiki_claim_section ON wiki_claim(section_id);

INSERT INTO _assert SELECT COUNT(*) = 7 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';
DROP TABLE IF EXISTS temp._assert;
PRAGMA user_version = 10;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS wiki_claim;
PRAGMA user_version = 9;
COMMIT;
