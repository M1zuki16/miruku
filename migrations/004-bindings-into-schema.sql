-- migrations/004-bindings-into-schema.sql
-- 目的：bindings 表并入 store 的 SCHEMA（H12），消除「首次使用时自建表」的第二条建库路径
-- 热点：H12
-- 前置 user_version = 3
-- 说明：该表在库中已存在（由 store/bindings.py 懒建），本迁移确保其结构被主 SCHEMA 覆盖；不含数据变更
-- 影响：bindings（无结构变化）
-- user_version: 4

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TABLE IF NOT EXISTS bindings (
    user_key     TEXT PRIMARY KEY,
    platform     TEXT NOT NULL,
    qq           TEXT,
    token_fp     TEXT,
    created_at   TEXT NOT NULL,
    last_sync_at TEXT,
    last_rating  INTEGER,
    note         TEXT
);
INSERT INTO _assert SELECT COUNT(*) = 8 FROM pragma_table_info('bindings');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM bindings;
DROP TABLE IF EXISTS temp._assert;
PRAGMA user_version = 4;
COMMIT;

-- [DOWN]
-- down 为空操作：bindings 在 004 之前就由 store/bindings.py 懒建，回滚不得删表（会丢绑定数据）。
BEGIN IMMEDIATE;
PRAGMA user_version = 3;
COMMIT;
