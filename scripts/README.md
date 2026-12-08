# scripts/

全部脚本从仓库根目录运行：`uv run python scripts/<name>.py`，`uv run` 会用项目的 `.venv`。
本文件只列这个目录里现存的脚本，按用途分组，每条写清前置与产物。

## 数据重建（离线，只用仓库内文件）

- `bootstrap_data.py` — 前置：`data/seed/` 的种子与 `seed.lock`；产物：`data/raw/*.json`
- `make_seed.py` — 前置：`data/raw/` 已刷新；产物：`data/seed/*.json.gz` + `seed.lock`
- `verify_dataset.py` — 前置：种子或旧快照；产物：无写盘，末行 `PASS` / `FAIL`
- `load_detail_tables.py` — 前置：库已建成；产物：5 张派生表（单事务，失败 `ROLLBACK`）
- `migrate.py` — 前置：`migrations/*.sql`；产物：schema 与 `user_version`（重跑是 no-op）
- `check_invariants.py` — 前置：已迁移的库；产物：无写盘，逐项 `PASS` / `FAIL`
- `backfill_server_release.py` — 前置：库已建成；产物：`sheet_server_availability`（可追溯）
- `backfill_alias_source.py` — 前置：迁移 002 已建列；产物：`aliases.source` / `added_at`
- `dedupe_aliases.py` — 前置：库已建成；产物：`idx_aliases_unique` + `reports/sampling/alias-dedupe-*.json`
- `wiki_ingest.py` — 前置：`data/wiki/` 快照与 `SOURCES.json`；产物：`wiki_*` 七表 + 两份报告
- `wiki_export.py` — 前置：库已建成；产物：`--export` 指定路径的 JSON

## 在线抓取与同步（需要网络；标 OAuth 的需要先绑定）

- `fetch_data_site.py` — 前置：能访问 miruku.dxrating.net；产物：`data/raw/dxdata_v1_site.json`
- `fetch_data.py` — 前置：能访问数据源；产物：`data/raw/` 下的 JSON
- `fetch_data_github.py` — 前置：能访问 GitHub；产物：`data/raw/` 下的 v1 结构 JSON
- `fetch_alt_dataset.py` — 前置：能访问 GitHub；产物：`data/raw/alt_maidata.json`（只有等级）
- `arcade_sync.py` — 前置：能访问 map.bemanicn.com；产物：`data/arcade/arcades.json`
- `df_sync.py`（OAuth：`stats` / `b50` / `upload`）— 前置：已绑定；产物：`df_*` 表
- `df_authcode_bind.py`（OAuth）— 前置：回调 `127.0.0.1/callback` 可用；产物：`data/secrets/` 下 token
- `validate_b50_live.py`（OAuth）— 前置：已绑定；产物：无写盘，逐格比对结果
- `wiki_capture.js` — 前置：目标页面已打开；产物：`wiki-<title>.md`（再交给 `wiki_ingest.py`）

## 评测与压测（调用真实模型，会产生费用）

- `build_golden_v2.py` — 前置：库已建成；产物：`tests/golden/*.yaml`
- `repeat_eval.py` — 前置：真实模型与库；产物：`reports/repeat-*.md` 与 `.json`
- `test_fuzzy.py` — 前置：真实模型与库；产物：`reports/fuzzy-test-*.md` 与 `.json`

## 自查与清理（不写业务数据）

- `offline_smoke.py` — 前置：依赖已装；产物：无写盘，`MOCK=1` 下的断网自检
- `check_env_example.py` — 前置：无；产物：无写盘，核对 `.env.example` 与 `Settings`
- `check_links.py` — 前置：无；产物：无写盘，Markdown 相对链接检查
- `check_prompt_contract.py` — 前置：无；产物：无写盘，提示词契约检查
- `check_intel_sources.py` — 前置：能访问 B 站与 info-maimai.sega.jp（`--offline` 用夹具）；产物：无写盘，逐源可达性与字段形状检查，末行 `PASS` / `FAIL`
- `clean.py` — 前置：无；产物：删 `__pycache__` / `.pytest_cache` / 散落 `.pyc`

## 备份与日常入口

- `backup_data.py` — 前置：`data/raw/` 有数据；产物：`dist/miruku-data-YYYYMMDD.zip`
- `db_backup.py` — 前置：`data/miruku.db` 存在；产物：`data/backups/` 下副本与 schema dump
- `tasks.ps1` — 前置：Windows + PowerShell；产物：无，等价 Makefile 的日常入口

两件事分开看：换快照的顺序见 `docs/conventions.md §2.3`（四步，顺序不能换）；
提交格式见 `docs/conventions.md §3`；数字口径见 `docs/data.md §4`。

最后核对：v1.0.0 · 2026-12-08
