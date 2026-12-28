# 代码结构

**§1 一句话。** 数字由 `miruku/domain/` 的纯函数算，模型只决定调哪个工具、把返回值说成人话。这不是洁癖：早期版本让模型直接报数字，同一个问题问三次能给出三个答案，而且看不出错在哪。

## §2 分层

依赖方向只有一个，箭头左边不 import 右边：

```
domain  ←  store  ←  agent  ←  service  ←  api / cli
   ↑
  kb（独立，不依赖 store）
```

| 目录 | 负责 | 不负责 |
|---|---|---|
| `miruku/domain/` | 纯计算：Rating、B50 取枠、别名归一化、配练分档 | 读库、联网、读配置 |
| `miruku/store/` | 建表、装载、查询、水鱼同步 | 任何业务判断（阈值、分档在 domain） |
| `miruku/kb/`、`miruku/wiki/` | BM25 索引与检索，纯内存 | 持久化、改写语料 || `miruku/agent/` | 工具定义、工具循环（最多 6 步） | 直接拼 SQL、算数字 |
| `miruku/adapters/` | 外部 IO：B 站、BEMANICN、官方情报站、水鱼 OAuth | 业务规则 |
| `miruku/api/` | FastAPI 路由 + 单文件前端 | 计算、会话状态 |
| `miruku/service.py` | 会话、上下文裁剪、SSE 流式 | 领域计算 |
| `miruku/cli/` | typer 命令 | 领域计算 |

**§2.1 硬规矩。** `domain/` 不 import 任何上层模块。破了这条，单测会开始发网络请求，而且没人能一眼看出来是哪里引入的。

**§2.2 越界示例。** 容差、偏移、取整这类「小小的调整」只能出现在 domain。以前有一处 `+0.3` 加在工具层，结果两个入口给出两个答案——这就是 `docs/conventions.md §4.1` 存在的原因。

**§2.3 同一件事只有一个实现，CLI 与接口共用。** `cli/` 与 `api/` 是同一层的两个入口，凡是「怎么裁剪会话」「我到底有没有成绩快照」这类判断，都调上层已有的函数（`service._trim_rounds`、`store.divingfish.snapshot_summary`），不许各写一份。这两处都各写过两份：CLI 按 20 条消息硬裁会切出孤儿 tool 消息，`status` 只看 `bindings` 会说「未绑定」而 B50 明明可用。两个入口各说一套，用户就不知道该信哪个。

## §3 启动链路

`app.build_context()` 依次做：

1. **选数据集**（`_pick_dataset`）：按 `site → official → github → v2` 找第一个通过大小与可解析校验的文件；`MIRUKU_DATA_SOURCE` 可强制指定；
2. **建库**（`ensure_db`）：空库时装数据集、补丁、别名语料、国服曲库、百科；已有数据则只补 `cn_songs`（幂等）；
3. **建索引**：规则语料 5 份进 BM25，百科快照单独一份索引；
4. **装工具**：`build_tools()` 注册 16 个工具，工具上下文里带连接、库、地区、账本。

`data/miruku.db` 删掉之后走第 2 步重建，前面不需要任何手工步骤。

## §4 一次提问

1. `api` 收消息 → `ChatService` 取会话（保留最近 8 个 user 轮，按轮裁，不按消息条数）；
2. 拼系统提示词：`prompts/10–40` 四层 + 地区 / 版本 / 数据日期；
3. 调模型。模型要么直接回答，要么返回工具调用；
4. 工具在 `agent/tools/` 执行，返回值截断（`_summarize`，默认 240 字符）后回给模型；
5. 重复 3–4，直到出文本或达到 `MIRUKU_LLM_MAX_STEPS`（默认 6）；
6. 文本逐段推给前端（SSE），同时记录工具名与耗时。

**§4.1 日志里的摘要。** 工具返回值**原样**回给模型（不截断，否则模型会看到残缺 JSON）。`ToolCallRecord.result_summary` 只保留前 240 字符，用于日志与评测展示；两者刻意分开，改一处不会影响另一处。

**§4.2 错误分类。** LLM 调用失败共 9 类：`no_key`、`auth`、`rate_limit`、`timeout`、`network`、`server`、`bad_request`、`http`、`unknown`。其中可重试的是 `rate_limit` / `timeout` / `network` / `server` / `unknown`。接口与 SSE 都带 `code`，日志只记类别与状态码，不记 key、不记完整请求 ID。

## §5 目录

```
miruku/
  domain/       rating.py（公式）b50.py（取枠）practice.py（分档排序）
                alias.py（归一化）models.py（数据结构）tolerance.py / content_safety.py
  store/        schema.py（DDL + 版本）loader.py（装载）repo.py（查询）
                divingfish.py（成绩）sync*.py（增量）df_merge.py（合并）bindings.py
  kb/           bm25.py（检索）wiki.py（百科索引）
  wiki/         ingest.py（快照结构化）
  agent/        loop.py（工具循环）prompts.py（读四层）tools/（16 个工具）
  adapters/     bilibili.py bemanicn.py official_intel.py intel_sources.py divingfish_oauth/
  api/          main.py + static/index.html（单文件，无构建）
  cli/          main.py（ask/chat/data/status/bind/unbind/eval）
prompts/        运行时提示词，程序只读这四个文件
scripts/        数据重建、在线同步、评测、检查
migrations/     手写 SQL，按序号执行
tests/          unit/（pytest）+ golden/（评测用例）
```

## §6 改动放哪

| 要改什么 | 改哪里 | 顺带要做的 |
|---|---|---|
| 加工具 | `agent/tools/` 新建文件 → `tools/__init__.py` 注册 | 补单测；提示词 `30-tools.md` 加一行 |
| 加情报源 | `adapters/intel_sources.py` 里加一节 → `collect()` 汇总 | 改 `docs/data.md §2.3`、`prompts/20-tasks.md`、`tests/unit/test_intel_sources.py` |
| 改公式或系数 | 先 `docs/data.md §4`，再 `domain/rating.py` | 边界格测试必须覆盖 |
| 改表结构 | `store/schema.py` + 新 `migrations/0xx-*.sql` | 升 `SCHEMA_VERSION`；`tests/unit/test_migrations.py` |
| 加接口 | `api/main.py` + `static/index.html` | 补 `tests/unit/test_api*.py` |
| 改语气 | `prompts/10–40` | 跑 `check_prompt_contract.py` 与回放 |
| 加评测用例 | `tests/golden/questions-v2.json` | 跑 `build_golden_v2.py` 重新生成 yaml |

## §7 不变量

| 不变量 | 检查方式 |
|---|---|
| domain 不依赖上层 | `grep -R "miruku\.\(store\|agent\|api\|cli\)" miruku/domain` 必须无输出 |
| 工具 schema 与 handler 签名一致 | `tests/unit/test_tool_contract.py`（参数必须真在签名上、`required` 不许指向不存在的键、`ctx` 不许漏进 schema、提示词必须点名 16 个工具） |
| 只用仓库内文件就能建库 | `tests/unit/test_seed_and_corpus.py` |
| 规则语料 5 份齐全且可建索引 | `tests/unit/test_kb_and_tools.py` |
| 情报源分层：官方层不可用时第三方不顶替 | `tests/unit/test_intel_sources.py` |
| 前端没有外部 JS 依赖 | `tests/unit/test_index_static.py` |

## §8 取舍

**§8.1 单文件前端。** 没有组件复用、改样式全靠手写；换来 clone 下来就能跑。超过三个视图再拆。

**§8.2 BM25 而不是向量检索。** 语料几十 KB，BM25 加阈值够用，还能解释命中原因；向量库多一份索引文件与一层依赖。

**§8.3 工具返回值带公式。** `calc_single_rating` 与 `required_achievement` 的返回里都含公式与代入过程，模型照着念就不容易编（2026-12-10 补上 `required_achievement.formula`：不返回算式时模型会自己造一条「定数 × 达成率系数 × 100」）。比在提示词里反复写「不要心算」有效。

最后核对：v1.0.0 · 2026-12-10
