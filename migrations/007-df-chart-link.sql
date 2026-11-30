-- migrations/007-df-chart-link.sql
-- 目的：新增 df_chart_link，把主库谱面与 df_music 用 (internal_id, type) 显式连起来（D10=B/H2）
-- 热点：H2
-- 前置 user_version = 6
-- 说明：linked_by=internal_id 的精确行数由数据决定（本机 5,562）；none 兜底（本机 1,893）。title 兜底仍在 df_merge 运行期，不落库
-- 影响：df_chart_link（新表，每张谱面 1 行）+ 1 索引
-- user_version: 7

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'sheets', COUNT(*) FROM sheets;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart_link';

CREATE TABLE df_chart_link (
    sheet_id    TEXT PRIMARY KEY,
    df_song_id  INTEGER,
    df_type     TEXT,
    linked_by   TEXT NOT NULL,
    fetched_at  TEXT,
    CHECK (linked_by IN ('internal_id','title','none'))
);

INSERT INTO df_chart_link (sheet_id, df_song_id, df_type, linked_by, fetched_at)
SELECT sh.id,
       CASE WHEN m.song_id IS NULL THEN NULL ELSE sh.internal_id END,
       CASE WHEN m.song_id IS NULL THEN NULL ELSE m.type END,
       CASE WHEN m.song_id IS NULL THEN 'none' ELSE 'internal_id' END,
       strftime('%Y-%m-%dT%H:%M:%SZ','now')
FROM sheets sh
LEFT JOIN df_music m
       ON m.song_id = sh.internal_id
      AND ((sh.type = 'dx' AND m.type = 'DX') OR (sh.type = 'std' AND m.type = 'SD'));

INSERT INTO _assert SELECT (SELECT COUNT(*) FROM df_chart_link) = (SELECT n FROM _before WHERE k = 'sheets');
INSERT INTO _assert SELECT (SELECT COUNT(DISTINCT sheet_id) FROM df_chart_link) = (SELECT n FROM _before WHERE k = 'sheets');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM df_chart_link WHERE linked_by = 'internal_id' AND df_song_id IS NULL;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM df_chart_link WHERE linked_by = 'none' AND (df_song_id IS NOT NULL OR df_type IS NOT NULL);
INSERT INTO _assert SELECT COUNT(*) = 0 FROM df_chart_link l JOIN sheets sh ON sh.id = l.sheet_id
    WHERE l.linked_by = 'internal_id' AND l.df_song_id <> sh.internal_id;

CREATE INDEX IF NOT EXISTS idx_df_link_song ON df_chart_link(df_song_id);
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 7;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _assert SELECT COUNT(*) = 1 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart_link';
DROP TABLE df_chart_link;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart_link';
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 6;
COMMIT;
