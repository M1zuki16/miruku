-- migrations/006-df-chart.sql
-- 目的：新增 df_chart，把 df_music 的 ds/levels/cids 三个 JSON 位置数组拆成行（D13/H5）；df_music 的 JSON 列保留不动
-- 热点：H5 H2
-- 前置 user_version = 5
-- 守恒：df_chart 行数 == SUM(json_array_length(df_music.ds))
-- 影响：df_chart（新表）
-- user_version: 6

-- [UP]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _before SELECT 'n', SUM(json_array_length(ds)) FROM df_music;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart';

CREATE TABLE df_chart (
    song_id     INTEGER NOT NULL,
    seq         INTEGER NOT NULL,
    difficulty  TEXT NOT NULL,
    ds          REAL,
    level_label TEXT,
    chart_id    INTEGER,
    fetched_at  TEXT,
    PRIMARY KEY (song_id, seq)
);

INSERT INTO df_chart (song_id, seq, difficulty, ds, level_label, chart_id, fetched_at)
SELECT m.song_id,
       CAST(j.key AS INTEGER),
       CASE CAST(j.key AS INTEGER)
            WHEN 0 THEN 'basic' WHEN 1 THEN 'advanced' WHEN 2 THEN 'expert'
            WHEN 3 THEN 'master' WHEN 4 THEN 'remaster' END,
       CAST(j.value AS REAL),
       CASE WHEN m.levels IS NULL THEN NULL
            ELSE json_extract(m.levels, '$[' || CAST(j.key AS INTEGER) || ']') END,
       CASE WHEN m.cids IS NULL THEN NULL
            ELSE CAST(json_extract(m.cids, '$[' || CAST(j.key AS INTEGER) || ']') AS INTEGER) END,
       m.fetched_at
FROM df_music m, json_each(m.ds) j
WHERE m.ds IS NOT NULL AND json_valid(m.ds)
  AND CAST(j.key AS INTEGER) BETWEEN 0 AND 4;

INSERT INTO _assert SELECT (SELECT COUNT(*) FROM df_chart) IS (SELECT n FROM _before WHERE k = 'n');
INSERT INTO _assert SELECT COUNT(*) = 0 FROM df_chart WHERE ds IS NULL AND (SELECT n FROM _before WHERE k = 'n') > 0;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM df_chart WHERE difficulty IS NULL;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 6;
COMMIT;

-- [DOWN]
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
CREATE TEMP TABLE _assert (ok INTEGER NOT NULL CHECK (ok = 1));
CREATE TEMP TABLE _before (k TEXT PRIMARY KEY, n);
INSERT INTO _assert SELECT COUNT(*) = 1 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart';
INSERT INTO _before SELECT 'rows', COUNT(*) FROM df_music;
DROP TABLE df_chart;
INSERT INTO _assert SELECT COUNT(*) = 0 FROM sqlite_master WHERE type = 'table' AND name = 'df_chart';
INSERT INTO _assert SELECT (SELECT COUNT(*) FROM df_music) = (SELECT n FROM _before WHERE k = 'rows');
DROP TABLE IF EXISTS temp._assert;
DROP TABLE IF EXISTS temp._before;
PRAGMA user_version = 5;
COMMIT;
