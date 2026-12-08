# 更新记录

格式约定（`docs/conventions.md §2`）：只记**对外可见**的变化。内部重构、注释、测试整理不进这里——它们不影响使用者，写进来只会稀释真正需要看的条目。

每条尽量给出「旧值 → 新值 → 怎么核对」。没有核对方式的条目，视为没有发生过。

## 未发布

### 功能

- **情报源分层**：`web_search` 从「只查两个 B 站官号」改为两层。官方层仍是两个官号，新增 maimai 官方情报站（`info-maimai.sega.jp`，`wp-json/thistheme/v1/articlesRest` 免鉴权 JSON）；第三方层是 B 站非官号资讯 UP（按舞萌向 + 情报向词过滤，官号一律排除）与百科快照（只给出处，不冒充最新）。口径见 `docs/data.md §2.3`，实现见 `miruku/adapters/intel_sources.py`；
- **开关**：`MIRUKU_INTEL_THIRD_PARTY=0` 关掉第三方层，行为回到「只查官方源」。

### 行为变更

- `web_search` 返回结构：去掉 `official_only` / `accounts` / `results[].account|server` 那一套，改为 `policy`（分层口径）+ `sources`（逐源 `ok` / `count` / `note`）+ `results[]`（`tier` / `source` / `site` / `date` / `account` / `matched`）+ `background`（百科出处）。调旧字段的调用方要跟着改；
- 官方站按发布日期倒序返回最近几篇，`matched` 只标注关键词是否命中；不再按关键词挑旧公告——站内维护通知里的「更新」会把半年前的补偿公告排到「本周更新」前面；
- 第三方层失败只标该源不可用，不影响官方层；两层都取不到才 `ok=false`。官方层不可用时不会拿第三方顶替；
- 提示词 `PROMPT_VERSION`：`1.0.7 → 1.0.8`（L2 第 64 行、L3 意图表改为分层引用口径）。

### 数据变更

- `data/wiki/*.md` 的「使用边界」横幅改为情报分层口径（官方层为准、本文件只作第三方背景），`SOURCES.json` 的 `chars` / `sha256` 同步；`wiki_*` 七表重灌后行数不变（3 / 81 / 29 / 136 / 14 / 38 / 21），`wiki_claim` 冲突仍为 0。

### 核对方式

```powershell
uv run python scripts/check_intel_sources.py     # 逐源真实可达性
uv run pytest -o addopts="" -q                   # 586 passed + 1 skipped
uv run ruff check .
uv run python scripts/verify_dataset.py
uv run python scripts/check_links.py
uv run python scripts/check_prompt_contract.py
uv run miruku eval --run --replay
```

## 1.0.0 — 2026-12-07

首个正式版本。版本号与 git tag `v1.0.0` 一致。

### 功能

- **查谱**：曲名 / 别名 / 罗马音 / 错字检索；谱面详情；按定数反查；全库统计；
- **算分**：单曲 Rating（含代入过程）、达成率反推、理论最高 B50；
- **配练**：按 Rating 分三档，档内按全服达成率与拟合定数排序，同会话不重复推；
- **情报**：B 站官号、BEMANICN 街机地图、本地百科快照（仅作背景）；
- **成绩**：水鱼绑定后读本人 B15 / B35；写入默认只预览，需显式确认；
- **三端**：CLI / HTTP API / 单文件 Web 界面（SSE、暗色模式、移动端可用）。

### 行为变更

- `.env.example` 的 `MIRUKU_MOCK` 默认值：`1 → 0`。原来照 README 复制配置会一直收到「（mock）已收到」，属于首次使用即失败；
- 模型错误返回：原来统一为「服务暂时不可用，请稍后重试」，现在按 9 类 `code` 返回（`no_key` / `auth` / `rate_limit` / `timeout` / `network` / `server` / `bad_request` / `http` / `unknown`），并带 `retryable`；
- 未配置 key 时不再请求上游：直接返回 `no_key`，不再白等一个超时或吃一个 401；
- 上下文裁剪：由「按消息条数保留 20 条」改为「按 user 轮次保留 8 轮」。工具调用密集的回合不再被压没；
- 会话回收：新增上限 200 与 24 小时 TTL；`POST /session/reset` 会真正清服务端上下文；
- 重试：不再重复插入用户提问，只替换失败的那条回复；
- 推荐去重：同一会话内已推荐曲目不重复；切服会重置账本（账本按地区隔离）；
- B50 新曲枠：默认含当前版本 + 上一版本（`MIRUKU_RATING_B15_INCLUDE_PREVIOUS=1`）。工具返回的 `policy` 字段是唯一可信来源。

### 数据变更

- 快照：`2026-12-02 → 2026-12-04`；规模 1,813 / 7,439 → **1,817 曲 / 7,455 谱**；
- 别名语料：**5,415 条**，来源列取值 `site` / `manual-2026-11-27` / `rules-5-alias-supplement`；
- 国服曲库：1,303 首，20 个版本；
- schema 版本：`11 → 12`（`migrations/012-tag-sheets-unique.sql`）；
- 理论上限（快照 2026-12-04）：国服 **16667**、日服 / 国际服 **16639**。旧值 16668 已作废，原因是把 B15 池子按「只算当前版本」计算。

### 修正

- 单测进程不再写运行日志（之前夹具异常会污染 `data/logs/api.log`）；
- `start.ps1` 端口占用时给出可操作提示，而不是直接失败；
- 收录为空与「国服未收录」在话术上分开，不再混用「下架」。

### 核对方式

```powershell
uv run pytest -o addopts="" -q        # 570 passed + 1 skipped
uv run ruff check .                   # 0 error
uv run python scripts/verify_dataset.py
uv run miruku eval --run --replay
```

最后核对：v1.0.0 · 2026-12-08
