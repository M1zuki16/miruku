-- migrations/008-wiki-core.sql
-- 目的：建百科骨架 3 表 —— wiki_article / wiki_section / wiki_term
-- 热点：H18
-- 前置 user_version = 7
-- 说明：本迁移只建表，不灌数据（灌数据走 Phase 4 的独立脚本）；四要素 site/source_url/license/fetched_at 逐行 NOT NULL（R11）
-- 影响：3 张新表（空）
-- user_version: 8

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';

CREATE TABLE wiki_article (
    article_id  INTEGER PRIMARY KEY,
    file        TEXT NOT NULL UNIQUE,
    site        TEXT NOT NULL,
    title       TEXT NOT NULL,
    source_url  TEXT NOT NULL,
    license     TEXT NOT NULL,
    license_url TEXT,
    fetched_at  TEXT NOT NULL,
    sha256      TEXT NOT NULL,
    chars       INTEGER NOT NULL,
    line_count  INTEGER NOT NULL
);

CREATE TABLE wiki_section (
    section_id    INTEGER PRIMARY KEY,
    article_id    INTEGER NOT NULL,
    seq           INTEGER NOT NULL,
    path          TEXT NOT NULL,
    heading_level INTEGER NOT NULL CHECK (heading_level IN (2,3)),
    text          TEXT NOT NULL,
    stale         INTEGER NOT NULL DEFAULT 0 CHECK (stale IN (0,1)),
    site          TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    license       TEXT NOT NULL,
    fetched_at    TEXT NOT NULL,
    UNIQUE (article_id, seq)
);

CREATE TABLE wiki_term (
    term_id    INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL,
    term       TEXT NOT NULL,
    definition TEXT NOT NULL,
    site       TEXT NOT NULL,
    source_url TEXT NOT NULL,
    license    TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE INDEX idx_wiki_term_section ON wiki_term(section_id);

INSERT INTO _assert SELECT COUNT(*) = 3 FROM sqlite_master WHERE type = 'table' AND name LIKE 'wiki_%';
DROP TABLE IF EXISTS temp._assert;
PRAGMA user_version = 8;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS wiki_term;
DROP TABLE IF EXISTS wiki_section;
DROP TABLE IF EXISTS wiki_article;
PRAGMA user_version = 7;
COMMIT;
