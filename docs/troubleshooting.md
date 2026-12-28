# 排障

按「症状 → 原因 → 处理」组织。每条都在本机复现过；没复现过的不写。

## §1 启动与运行

| 症状 | 原因 | 处理 |
|---|---|---|
| `uv: command not found` | uv 没装或不在 PATH | 装 uv；Windows 上 `start.ps1` 会找三个常见位置，都没有才报错 |
| `没有可用数据集` | `data/raw/` 为空（干净 clone） | `uv run python scripts/bootstrap_data.py --verify` |
| `数据库打不开（路径）：unable to open database file` | `MIRUKU_DB_PATH` 指到了目录，或所在目录不可写 | 改成可写的文件路径；不确定就删掉该文件，下次启动从 `data/seed` 重建（CLI 会直接把下一步打出来） |
| `数据库 schema 版本过旧（user_version=X < 12）` | 老库没跑迁移，结构缺新列/新表 | `uv run python scripts/migrate.py --up`；迁移只加不改，已有数据不丢 |
| 页面提示「服务没连上」 | 直接双击 `index.html` 打开的（`file://`） | 用 uvicorn 起服务后访问 `http://127.0.0.1:8000/`；文件方式打开时页面显示启动引导是预期行为 |
| 端口被占用 | 旧进程没关 | `start.ps1` 会自动顺延并在输出里说明；手工启动时换 `--port` |
| 服务能起，页面数据是旧的 | 页面连的是旧进程 | 看启动日志里的端口，关掉旧进程后重开 |
| 回答里出现「工具调用轮数已到上限」 | 模型在 `MIRUKU_LLM_MAX_STEPS` 步内没收敛（默认 6） | 把问题拆成两步问；确实需要多步就调大 `MIRUKU_LLM_MAX_STEPS`（更贵更慢） |
| 回答末尾出现「回答可能不完整」 | 流式回答没收到结束标记（上游断开、代理超时、服务重启） | 点「重试这条」；反复出现看 `data/logs/api.log` |

## §2 环境变量

全部以 `MIRUKU_` 开头，读 `.env`（`pydantic-settings`，多余键忽略）。

| 变量 | 默认 | 说明 |
|---|---|---|
| `MIRUKU_LLM_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容接口地址 |
| `MIRUKU_LLM_API_KEY` | 空 | 空着只能 mock 或回放 |
| `MIRUKU_LLM_MODEL` | `deepseek-flash` | 模型名 |
| `MIRUKU_LLM_TEMPERATURE` | `0` | 保持 0：数字类回答不要随机性 |
| `MIRUKU_LLM_MAX_STEPS` | `6` | 工具循环上限，调大更贵更慢 |
| `MIRUKU_LLM_TIMEOUT` | `60` | 单次请求超时（秒） |
| `MIRUKU_MOCK` | `0` | `1` = 完全离线，只回固定话术 |
| `MIRUKU_DATA_SOURCE` | `auto` | `site` / `official` / `github` / `v2` 可强制 |
| `MIRUKU_DB_PATH` | `data/miruku.db` | 数据库位置 |
| `MIRUKU_REGION_SERVER` | `cn` | 按哪个服筛收录：`cn` / `jp` / `intl` / `usa` / `all` |
| `MIRUKU_REGION_LABEL` | `国服 舞萌DX 2026 / CN1.56-F` | 页面显示的版本标签 |
| `MIRUKU_RATING_B15_INCLUDE_PREVIOUS` | `1` | B15 含几个上一版本；`0` = 只算当前版本 |
| `MIRUKU_RATING_AP_BONUS` | `true` | AP 是否 +1 |
| `MIRUKU_KB_MIN_SCORE` | `3.0` | 规则检索分数下限 |
| `MIRUKU_KB_MIN_COVERAGE` | `0.34` | 关键词覆盖率下限 |
| `MIRUKU_MAX_QUERY_CHARS` | `200` | 超长输入直接拒绝 |
| `MIRUKU_INTEL_THIRD_PARTY` | `true` | 情报检索是否并入第三方层（B 站资讯 UP、百科快照）；`0` = 只查官方源 |
| `MIRUKU_API_TOKEN` | 空 | 设了之后接口要带 `X-API-Token` 头 |

水鱼相关 `MIRUKU_DIVINGFISH_*` 只在要读自己 B50 时配置，键的含义见 `.env.example` 注释。

## §3 模型调用

接口与 SSE 返回的 `error.code` 共 **9 类**：五个常见项加四个兜底项（分档见 `docs/architecture.md §4.2`）。按下表处理，不要猜。

「能不能重试」看响应里的 `retryable`：`rate_limit` / `timeout` / `network` / `server` / `unknown` 为 `true`，前端据此给「重试这条」按钮；`no_key` / `auth` / `bad_request` 为 `false`，重试只会再失败一次。**服务端不自动重试**——重试是用户的动作，自动重试会把限流拖成更长的限流。

| code | 含义 | 处理 |
|---|---|---|
| `no_key` | 没配 key | 填 `MIRUKU_LLM_API_KEY`；此时不会请求上游，失败很快 |
| `auth` | key 无效 / 权限不足 | 换 key；不要重试 |
| `rate_limit` | 被限流 | 等一会再试；不可连续重试 |
| `timeout` | 超时 | 可重试一次；仍失败看网络 |
| `network` | 连不上 | 查代理 / DNS / 防火墙 |
| `server` | 上游 5xx | 稍后重试；连续出现查上游服务状态 |
| `bad_request` | 请求被上游拒绝 | 检查 `MIRUKU_LLM_MODEL` 是否该服务支持、参数是否越界 |
| `http` | 其它非 2xx | 看 `data/logs/api.log` 里的类别与状态码 |
| `unknown` | 认不出的异常 | 稍后重试；持续出现看日志 |

日志在 `data/logs/api.log`，只记错误类别与状态码，不记 key、不记完整请求 ID。`pytest` 不写这个文件。

## §4 数据问题

| 症状 | 先查 | 再查 |
|---|---|---|
| 某个数字和官网不一致 | 快照日期是否过期（`uv run miruku data`） | 是否属于 `docs/data.md §8` 的不确定项 |
| 国服有歌查不到 | 收录字段是否含 `cn` | 补丁层是否需要更新（`data/patches/cn_collection.yaml`） |
| 定数和别处差 0.1 | 是否分服差异（`level_conflict`） | 是否历史定数调整（`sheet_level_history`） |
| 条数对不上 | `scripts/verify_dataset.py` 哪一项 `MISMATCH` | 种子是否与 `seed.lock` 一致 |

## §5 备份与恢复

需要备份的只有三类：

| 东西 | 路径 | 丢了的后果 |
|---|---|---|
| 绑定关系与水鱼快照 | `data/miruku.db` 的 `bindings`、`df_*` 表 | 重新绑定、重新同步 |
| OAuth token | `data/secrets/divingfish_token.json` | 重新走一次授权 |
| 自己改过的数据 | `data/patches/`、`data/aliases/`、`data/wiki/` | 这些在 git 里，重新 checkout |

`data/raw/` 与曲库部分是构建产物，不需要备份。`scripts/backup_data.py` 会把原始 JSON 与清单打包到 `data/backups/`（已 gitignore）。

## §6 Docker

```bash
docker build -t miruku .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env miruku
```

镜像里不含 `.env`、`data/secrets`、`data/logs`、`*.db`；数据集在构建时从种子解压。对外暴露时必须设 `MIRUKU_API_TOKEN`，并且只把端口映射到回环地址。

## §7 已知限制

完整清单在 `docs/known-issues.md`，这里只列最常被问到的三条：

- 数据是快照，回答带数据日期，不保证与官网同步；
- wheel 里没有数据集与提示词，只能跑纯计算；
- QQ 机器人接入没有做，只支持 CLI / API / 网页。

最后核对：v1.0.0 · 2026-12-10
