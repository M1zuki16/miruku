# 更新记录

格式约定（`docs/conventions.md §2`）：只记**对外可见**的变化。内部重构、注释、测试整理不进这里——它们不影响使用者，写进来只会稀释真正需要看的条目。

每条尽量给出「旧值 → 新值 → 怎么核对」。没有核对方式的条目，视为没有发生过。

## 未发布

### 界面

- **Web 前端重做视觉层**：单文件、零构建不变（`docs/conventions.md §6.1`），但版式与组件整套重写。旧值：深蓝底 + 渐变标题 + 每条消息都描边的居中流；新值：中性灰阶配单一品牌色，56px 顶栏（状态 chip 收成带状态点的胶囊，窄屏单行横滑），对话区改成「用户右对齐气泡 + 助手通栏正文」（语义头像保留在 DOM 里、视觉收起），空状态换成两列推荐卡片，输入框改成圆角浮层 + 聚焦环，设置面板改成两列表格，表格 / 代码块 / 工具标签统一到一套描边与间距。没有新增依赖，也没有外部字体请求。核对：`uv run pytest -q tests/unit/test_index_static.py tests/unit/test_api.py`，并对照 `docs/images/webui.png`（已按新界面重截，1280×800，暗色主题）。
- **错误标题不再带 emoji**：`ERR_HEADLINE` 与收尾文案去掉了 `⚠️` / `⏳` 前缀，状态由配色承担；分类文案本身（未配 Key、鉴权失败、限流、超时、连接不稳等）不变，`tests/unit/test_index_static.py` 按 code 校验的六类照旧通过。

### 功能

- **情报源分层**：`web_search` 从「只查两个 B 站官号」改为两层。官方层仍是两个官号，新增 maimai 官方情报站（`info-maimai.sega.jp`，`wp-json/thistheme/v1/articlesRest` 免鉴权 JSON）；第三方层是 B 站非官号资讯 UP（按舞萌向 + 情报向词过滤，官号一律排除）与百科快照（只给出处，不冒充最新）。口径见 `docs/data.md §2.3`，实现见 `miruku/adapters/intel_sources.py`；
- **开关**：`MIRUKU_INTEL_THIRD_PARTY=0` 关掉第三方层，行为回到「只查官方源」。

### 行为变更

- `web_search` 返回结构：去掉 `official_only` / `accounts` / `results[].account|server` 那一套，改为 `policy`（分层口径）+ `sources`（逐源 `ok` / `count` / `note`）+ `results[]`（`tier` / `source` / `site` / `date` / `account` / `matched`）+ `background`（百科出处）。调旧字段的调用方要跟着改；
- 官方站按发布日期倒序返回最近几篇，`matched` 只标注关键词是否命中；不再按关键词挑旧公告——站内维护通知里的「更新」会把半年前的补偿公告排到「本周更新」前面；
- 第三方层失败只标该源不可用，不影响官方层；两层都取不到才 `ok=false`。官方层不可用时不会拿第三方顶替；
- 提示词 `PROMPT_VERSION`：`1.0.7 → 1.0.8`（L2 第 64 行、L3 意图表改为分层引用口径）；
- `required_achievement` 返回新增字段（只增不改，旧调用方可忽略）：`rating_at_percent` 是按返回达成率打出的**实际**单曲 Rating；`possible=false` 时给 `max_rating` / `max_rating_with_ap` 两个封顶分。原因：以前只回达成率，模型要自己乘，实测把「14.0 定数 100.0% = 302」说成「刚好拿到 300」。核对：`tests/unit/test_app_integration.py::test_required_achievement_returns_actual_rating`；
- `GET /status` 与 `miruku status --json` 新增 `snapshot` 字段：`{available, fetched_at, rating, record_count}`。此前 `bound=false` 只说明没走绑定，而「我的 B50」可能可用（只跑过 `df_sync` 的情况），两个入口现在调同一个 `store.divingfish.snapshot_summary`，不再各说一套。核对：`tests/unit/test_api.py::test_status_reports_snapshot_even_without_binding`、`tests/unit/test_cli.py::test_status_reports_snapshot_separately_from_binding`；
- `required_achievement` 返回新增 `formula`（与 `calc_single_rating` 同一个 `RatingResult.formula()`）：不给算式时模型会自己编一个，实测出现过「单曲 Rating = 定数 × 达成率系数 × 100」这种不存在的关系；核对：`tests/unit/test_app_integration.py::test_required_achievement_returns_actual_rating` 断言 `floor(14 × 21.6 × 1) = 302`；
- 提示词 `PROMPT_VERSION`：`1.0.8 → 1.0.9 → 1.0.10`（1.0.9 在 L4 数值段加「过程只转述、不自己乘」并去掉 L2 与 L4 重复的写作步骤；1.0.10 继续按 `docs/prompting.md §1.1` 去重，腾出 300 B 余量，两版语义都不变）；
- 配置项取值范围收紧并写进报错话术：`MIRUKU_LLM_MAX_STEPS` 1–20、`MIRUKU_LLM_TIMEOUT` 0–600、`MIRUKU_LLM_TEMPERATURE` 0–2、`MIRUKU_MAX_QUERY_CHARS` 1–4000、`MIRUKU_KB_MIN_COVERAGE` 0–1、`MIRUKU_KB_MIN_SCORE` 0–100、`MIRUKU_RATING_B15_INCLUDE_PREVIOUS` 0–3。以前 `MAX_STEPS=0` 会被静默接受（一次问答连工具都不调就收尾）；

### 修复

- **轮数上限收尾不再可能给空回答**：到 `MIRUKU_LLM_MAX_STEPS` 时，收尾那次请求不再携带工具（以前只在系统消息里写「请勿调用」，模型仍可返回 tool_calls，于是 `final_text` 是空串——前端显示「（空回答）」、CLI 打印空行）；模型仍不说话时给一句可读收尾。核对：`uv run pytest -q tests/unit/test_loop.py`（`test_max_steps_finalize_call_withholds_tools` / `test_max_steps_never_leaves_empty_answer` / `test_max_steps_stream_yields_readable_fallback`）；
- **CLI 前置失败不再吐 traceback**：`bind` / `status` / `data` / `unbind` / `ask` / `chat` / `eval` 统一走 `_build_context()`。没有数据集时给「先跑 `scripts/bootstrap_data.py --verify`」并以 1 退出；`MIRUKU_DB_PATH` 指到目录等情况给中文说明加下一步，不再是 `sqlite3.OperationalError` 原文加栈。核对：`tests/unit/test_cli.py::test_missing_dataset_fails_with_guidance_not_traceback`、`::test_unusable_db_path_fails_with_guidance`；
- **`miruku status` 分开报「绑定」与「成绩快照」**：只跑过 `df_sync`（没走 `bind`）时旧输出是「未绑定」，但「我的 B50」其实可用；现在多一行「成绩快照：已同步 <日期>，rating=…（「我的 B50」可用）」；
- **`miruku data` 的 B15 口径改成人话**：旧值 `{'include_previous_versions': 1, 'cn_current_version': …}` → 新值 `B15 口径：国服 舞萌DX 2026（当前版本 + 上 1 个版本） / 数据版本 MAGiCAL`；
- **`ask --mock` 不再暗示工具跑过**：旧值「（mock）已收到问题，工具链路可用。」（mock 路径其实 0 次工具调用）→ 新值「（mock）固定话术：本次没有调用模型，也没有执行任何工具。」；
- **SSE 提前结束标「回答可能不完整」**：没收到 `done` 就断流时，旧实现把半段文本当完整回答渲染；现在补一行提示并给「重试这条」；
- **`cli chat` 复用按轮裁剪**：从「20 条非 system 消息」硬裁改为 `service._trim_rounds(limit_rounds=10)`，截断点不再可能落在工具对中间留下孤儿 tool 消息；
- **单测基线现在有人盯着**：新增 `scripts/check_test_baseline.py`，把 README §7 的 `passed` / `skipped` 与实测逐项比对（CI 与 `make baseline` / `.\scripts\tasks.ps1 baseline` 都跑）。起因是上一批发现的那条 skip——文档写着「1 skipped」，实际那条用例永远不会执行，两边都没人发现。它这一轮抓到 **4 次**数字漂移（602 → 616 → 619 → 634 → 642 都是我自己加测试没同步文档，每次都是它先喊出来）；
- **配置写错不再是一屏英文栈**：`MIRUKU_LLM_TIMEOUT=abc` 以前抛 pydantic 的 `ValidationError`（带 `For further information visit …`），现在 `get_settings()` 收成一句中文，点名变量并写清该填多少（`MIRUKU_LLM_TIMEOUT 应为 0–600 秒（默认 60）`），CLI 走 `_settings()` 直接给这一句并退出 1。核对：`tests/unit/test_config.py`（11 组越界 + 边界内生效 + 默认值自检 + `.env.example` 覆盖）；
- **配置写错时服务不再「起来了但每个请求 500」**：`api/main.py` 加了 `lifespan`，启动即校验配置，坏配置当场失败并带「服务未启动」；此前 `get_ctx()` 懒加载，`/health` 回的是光秃秃的 `Internal Server Error`，`start.ps1` 还会照常打开浏览器。核对：`tests/unit/test_api.py::test_startup_fails_fast_on_bad_config`；
- **`start.cmd` 的中文不再乱码，并且真的能跑**：加 `chcp 65001` 前移（在任何非 ASCII 行之前）。之前它在本机 **完全解析不了**——没有 `chcp` 时中文按 GBK 读，`chcp` 会被吞进上一行的 `rem` 里；补丁后又踩到「LF 行尾的批处理被 cmd 读错」，一并规范成 CRLF。核对：`tests/unit/test_ps1_encoding.py`（`.cmd` 不许带 BOM、必须 CRLF、`chcp` 必须在第一个非 ASCII 行之前）+ 真跑一次见到 `正在启动咪璐库...`；
- **`scripts/clean.py` 会顺手收掉旧评测报告**：`reports/eval-*.md|json` 按组只留最近 10 组（`--keep-evals`，0 关闭）。核对：`tests/unit/test_clean.py`（12 组删最旧 2 组、留 N、`keep=0` 不删、无 `reports/` 不报错）；
- **基线比对补上 xfail/xpass 盲区**：`scripts/check_test_baseline.py` 现在把 `xfailed` / `xpassed` 也读出来，出现就报（它们既不算 passed 也不算 skipped，只比两个数会让总数静默偏一位）；
- **`scripts/tasks.ps1` 补 UTF-8 BOM**：中文 Windows 的 PowerShell 5.1 会把无 BOM 的 `.ps1` 按 GBK 读，中文里的字节被吃进引号后报 `TerminatorExpectedAtEndOfString`——加 `baseline` 目标时撞上，脚本整个跑不起来。`start.ps1` 一直带 BOM，现在两边一致，文件头也写明了原因；
- **两个一次性探针转成正式护栏**：`tests/unit/test_rating_independent_grid.py`（7 定数 × 21 达成率 × AP 两态 = 294 格，用 `Fraction` 另写一遍实现交叉验证，**不 import** 被测系数表）与 `tests/unit/test_tool_contract.py`（16 个工具的 schema 参数必须真在 handler 签名上、`required` 不许指向不存在的参数、`ctx` 不许漏进 schema、提示词必须点名每个工具）。写这条时它立刻抓到一次真问题：去重删表后 `bilibili_search` 名字消失了。其余 `reports/_qa_*.py` 已删。

### 文档

- `docs/troubleshooting.md §3`：`error.code` 从「只有五类」改为 **9 类**（五常见 + 四兜底），补 `server` / `bad_request` / `http` / `unknown` 四行，并写明「服务端不自动重试，能不能重试看 `retryable`」——与 `docs/architecture.md §4.2` 对齐；
- `docs/data.md §4.1.4`（新增）：AP 那 1 分的前提是达成率 ≥ 100%，判断点只有 `miruku/domain/rating.py::ap_applies`，工具层不再自己判断；
- `docs/data.md §3.4`：建库耗时「十几秒」→「本机实测 1–2 秒」；
- `README.md §2 / §7`：单测基线 `586 passed + 1 skipped` → `642 passed、0 skipped`，并删掉「这两个数字写在 `Makefile` 与 CI 里」这句不成立的说法（CI 只跑命令，不比对个数）；
- `tests/README.md §3`：重写 skip 段——`test_b50_summary_uses_snapshot` 现在自己造最小快照，不再依赖本机水鱼数据；
- `docs/prompting.md §2.1`（新增）与 `prompts/40-format.md` 数值段：数字「只转述、不重算」——中间值只引用工具返回的 `formula` / `percent` / `rating_at_percent`，不自己乘系数、不补工具没给的数。起因是验收抽查里两次「最终数字对、中间过程错」（`floor(296.81)`、`14.0 × 100.0% × 20.89`）。为守住 17,000 B 体积上限，同批删掉了 L2 与 L4 重复的两处写作步骤（`docs/prompting.md §1.1`）；
- `docs/troubleshooting.md §1`：补 `数据库打不开`、`schema 版本过旧`、`工具调用轮数已到上限`、`回答可能不完整` 四种症状与处理；
- `README.md §7`：基线改为 `642 passed、0 skipped`，并写明它由 `scripts/check_test_baseline.py` 守着，不再是「放在那里等人发现」；
- `tests/golden`：新增用例 `V2-D15`（定数 14.0 / 目标 300 → 实际 302），`ground_required` 现在把实际分数与算式一并进 checks，oracle 用例总数 88 → 89；
- `tests/golden` `V2-F02`（空输入给引导）的检查项放宽：原来要求原文含「查谱面 / 定数 / 曲名」三选一，而模型回「想查哪首歌、算多少分，还是让我挑几首该练的谱？」同样满足意图却判失败——这是检查写死成 oracle 措辞，不是行为回归。现在改成「必须提到谱面/曲名/歌/定数/算分/练之一」且「不许出现『输入为空』『无法处理』『抱歉』」。核对：`miruku eval --run --only V2-F02` 连跑 3 次全过；全量 89/89；
- `prompts/README.md`：新增「版本」表，`scripts/check_prompt_contract.py` 现在**强制**核对表首行与 `PROMPT_VERSION`，缺表算违规（`no-version-table`）——以前是「README 若列了才比对」，等于没比对（`docs/prompting.md §6`）；
- `docs/prompting.md §6.1`（新增）：四层体积 17,000 B 是硬上限，加规则先按 §1.1 去重、不要抬上限；
- `Makefile` / `scripts/tasks.ps1`：新增 `baseline` 目标（README §4 承诺两边一一对应）；`tasks.ps1` 采「基线见 README §7」「回放 83/83」的新口径；
- `README.md §4`：补「清缓存」一行（`reports/` 只留最近 10 组评测）；
- `docs/conventions.md §4.6`（新增）：带中文的 `.ps1` 必须 UTF-8 BOM、`.cmd` 必须在首个非 ASCII 行之前 `chcp 65001`，并写明两天内踩到两次；
- `docs/architecture.md §2.3`（新增）：CLI 与接口是同一层的两个入口，共用 `service._trim_rounds` / `store.divingfish.snapshot_summary`，不许各写一份；§7 的「工具 schema 与 handler 签名一致」改指向 `tests/unit/test_tool_contract.py`；§8.3 补上 `required_achievement.formula`；
- `docs/known-issues.md KI-05`：补记 Windows 侧已补验（`tasks.ps1` 此前在本机跑不起来），macOS 仍未验；
- `.env.example`：给 `TEMPERATURE` / `MAX_STEPS` / `TIMEOUT` / `KB_MIN_*` / `MAX_QUERY_CHARS` 补取值范围注释，与报错话术一致。

### 数据变更

- `data/wiki/*.md` 的「使用边界」横幅改为情报分层口径（官方层为准、本文件只作第三方背景），`SOURCES.json` 的 `chars` / `sha256` 同步；`wiki_*` 七表重灌后行数不变（3 / 81 / 29 / 136 / 14 / 38 / 21），`wiki_claim` 冲突仍为 0。

### 核对方式

```powershell
uv run python scripts/check_intel_sources.py     # 逐源真实可达性
uv run pytest -o addopts="" -q                   # 642 passed、0 skipped
uv run python scripts/check_test_baseline.py     # 文档基线 vs 实测
uv run ruff check .
uv run python scripts/verify_dataset.py
uv run python scripts/check_links.py
uv run python scripts/check_prompt_contract.py
uv run miruku eval --run --replay                # 83/83
uv run miruku eval --run                         # 真模型 89/89（2026-12-10 实测，PROMPT_VERSION 1.0.10）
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
