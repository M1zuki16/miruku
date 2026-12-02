-- migrations/009-wiki-semantic.sql
-- 目的：百科语义 3 表 —— wiki_mechanic / wiki_server_diff / wiki_version_note
-- 热点：H18 H19
-- 前置 user_version = 8
-- 说明：state 与 dimension 用 CHECK 限定值域（C3）；四要素逐行 NOT NULL（R11）
-- 影响：3 张新表（空）
-- user_version: 9

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
INSERT INTO _assert SELECT COUNT(*) = 3 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';

CREATE TABLE wiki_mechanic (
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
CREATE INDEX idx_wiki_mechanic_state ON wiki_mechanic(state);

CREATE TABLE wiki_server_diff (
    diff_id     INTEGER PRIMARY KEY,
    section_id  INTEGER NOT NULL,
    dimension   TEXT NOT NULL CHECK (dimension IN ('框体','账号','判定','收录','机制','曲目','系统')),
    summary     TEXT NOT NULL,
    site        TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX idx_wiki_diff_dimension ON wiki_server_diff(dimension);

CREATE TABLE wiki_version_note (
    note_id     INTEGER PRIMARY KEY,
    section_id  INTEGER NOT NULL,
    version     TEXT NOT NULL,
    note        TEXT NOT NULL,
    site        TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
CREATE INDEX idx_wiki_version_note_version ON wiki_version_note(version);

INSERT INTO _assert SELECT COUNT(*) = 6 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';
DROP TABLE IF EXISTS temp._assert;
PRAGMA user_version = 9;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS wiki_version_note;
DROP TABLE IF EXISTS wiki_server_diff;
DROP TABLE IF EXISTS wiki_mechanic;
PRAGMA user_version = 8;
COMMIT;
