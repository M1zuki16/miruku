# 数据与算分定义

**§1 范围。** 本文定义两件事：数据从哪来、数字怎么算。任何改动只要会让数字变化，必须先改本文，再改代码；顺序反了就会出现「代码是对的、文档是旧的」这种最难发现的问题。

**§1.1 术语。** 本文里「定数」指谱面内部精确难度值（如 14.7），「等级」指标称档位（如 14+）；两者不是一回事，混用会导致一整类错误。数据和代码里统一用 `internal_level` 与 `level`。

## §2 数据来源

| 数据 | 来源 | 落盘位置 | 快照日期 |
|---|---|---|---|
| 曲目 / 谱面事实 | [dxrating.net](https://dxrating.net) 官网公开 JSON | `data/seed/dxdata.json.gz` → `data/raw/dxdata_v1_site.json` | 2026-12-04 |
| 国服收录与版本 | 社区整理 CN 曲库（CrazyKidCN） | `data/seed/alt_maidata.json.gz` → `data/raw/alt_maidata.json` | 2026-12-04 |
| 别名 | 官网自带 + 手工整理 + 包内补充表 | `data/aliases/aliases.csv` | 2026-11-27 |
| 规则语料 | 手写，按本项目的用法校对 | `miruku/resources/kb/` | 随代码 |
| 国服收录补丁 | 人工核对后逐条改 | `data/patches/cn_collection.yaml` | 2026-12-02 |
| 百科背景 | 萌娘百科（CC BY-NC-SA 4.0）、Fandom（CC BY-SA 3.0） | `data/wiki/` | 2026-12-07 |

**§2.1 优先级。** 运行时按 `site → official → github → v2` 找数据集（`miruku/app.py::_pick_dataset`）。`MIRUKU_DATA_SOURCE` 可以强制指定，非法值回落到 `auto`。

**§2.2 百科不参与算分。** `data/wiki/` 只用于回答术语、机制、版本沿革。定数、物量、收录、Rating、规模这些数值一律走数据库与工具，百科里出现的数字不采用。这条没有例外。

**§2.3 情报源分层。** 版本、新曲、活动、赛事这类会过期的信息走 `web_search`，来源分两层，互不兜底：

| 层 | 来源 | 用法 |
|---|---|---|
| 官方 | B 站两个官号（国服 `481648327` / 日服 `552507635`）；maimai 官方情报站 `https://info-maimai.sega.jp/`（`wp-json/thistheme/v1/articlesRest`，免鉴权 JSON） | 可以直接引用；两层冲突以本层为准 |
| 第三方 | B 站非官号资讯 UP（标题须含情报向词、标题或简介含舞萌向词，官号一律排除）；百科快照 `data/wiki/`（带抓取日期，只作背景） | 只能标「第三方，未核实」；不得说成官方口径，也不得据此断言版本事实 |

第三方层用 `MIRUKU_INTEL_THIRD_PARTY` 控制（默认开）。官方站按发布日期倒序给最近几篇，`matched` 只标注关键词是否命中——**不按关键词挑旧公告**：站内维护通知常带「更新」二字，按它挑会把半年前的补偿公告排到「本周有什么更新」前面。`matched=false` 的条目只说明「官方最近发过什么」，不能当成相关证据。情报条目带 `date`，引用时必须写日期——「这周有什么」不能用半年前的条目回答。

## §3 数据库

SQLite 单文件（默认 `data/miruku.db`），schema 版本 12，迁移脚本在 `migrations/`，按序号执行。

**§3.1 核心表。** `songs`（曲目）、`sheets`（谱面）、`versions`（版本与上线日）、`cn_songs`（国服收录）、`aliases`（别名，带 `source` 列）。

**§3.2 派生表。** `sheet_note_counts`（物量分项）、`sheet_tolerance`（容差）、`sheet_level_history`（定数调整史）、`sheet_server_override` / `sheet_server_availability`（分服差异）。

**§3.3 水鱼层。** `df_*` 表存本人成绩快照与派生统计；没有绑定或没有同步时工具返回 `available=false`，不报错。

**§3.4 数据库是产物。** `data/miruku.db` 不入库、可删除。下次启动从 `data/seed/` 重建，本机实测 1–2 秒（1,817 曲 / 7,455 谱全量装载）。

## §4 算分定义

### §4.1 单曲 Rating

```
单曲 Rating = floor(定数 × 评价系数 × min(达成率, 100.5%))
            + (AP 时为 1，否则 0)
```

顺序不能变：**先乘、再 floor、最后加 AP 的 1**。先加 1 再 floor 在 0.5 边界上会差 1 分。

**§4.1.1 评价系数。** 按达成率分档，档位下界含、上界不含：

| 评级 | 达成率下限 | 系数 |
|---|---|---|
| SSS+ | 100.5% | 22.4 |
| SSS | 100.0% | 21.6 |
| SS+ | 99.5% | 21.1 |
| SS | 99.0% | 20.8 |
| S+ | 98.0% | 20.3 |
| S | 97.0% | 20.0 |
| AAA | 94.0% | 16.8 |
| AA | 90.0% | 15.2 |
| A | 80.0% | 13.6 |
| BBB | 75.0% | 12.0 |
| BB | 70.0% | 11.2 |
| B | 60.0% | 9.6 |
| C | 50.0% | 8.0 |
| D | 40.0% | 6.4 |

40% 以下还有四档，系数 4.8 / 3.2 / 1.6 / 0.0，没有评级名。

**§4.1.2 为什么用 Decimal。** `13.7 × 21.6 × 1.003 = 296.99999…`，浮点会让结果掉 1 分。实现里用 `Decimal` 计算再 `ROUND_FLOOR`，测试逐格复算（`tests/unit/test_rating.py`）。

**§4.1.3 已知不可达点。** 系数跳变导致部分目标分拿不到，`required_achievement` 会返回「首个达到或超过目标」的达成率，因此可能略超目标。这是设计行为，不是取整错误。

**§4.1.4 AP 的前提。** 那 1 分只在达成率达到 100% 时生效——低于 100% 在游戏里不可能是 AP / AP+。开关由 `MIRUKU_RATING_AP_BONUS` 控制（见 §8）。判断点只有一处：`miruku/domain/rating.py::ap_applies`，工具层不各自判断，否则换个入口就会多 1 分（`docs/conventions.md §4.1`）。

### §4.2 反推达成率

给定定数与目标单曲 Rating，从高到低扫档位，返回最小可达成的达成率（精确到 `0.0001%`，向上取）。返回 `None` 表示 SSS+ 也达不到，此时工具会说明「定数太低」。

### §4.3 总 Rating（B50）

```
总 Rating = B15 + B35   （求和，不是平均）
B15 = 新曲枠里单曲 Rating 最高的 15 张
B35 = 其余谱面里单曲 Rating 最高的 35 张
```

**§4.3.1 新曲枠范围。** 默认「当前版本 + 上一版本」，由 `MIRUKU_RATING_B15_INCLUDE_PREVIOUS` 控制（默认 `1`）。工具返回的 `policy` 字段是唯一可信来源，文档与工具冲突时以工具为准。

**§4.3.2 归类依据。** 按**谱面自身**的上线版本，不是乐曲首发版本。后期追加 Re:MASTER 的谱面算追加那一版的新曲。

**§4.3.3 当前版本判定。** `versions` 表里上线日最大的那条。同日多版本会抛错而不是随便挑一个。

### §4.4 配练分档

| 档 | 全服达成率 | 含义 |
|---|---|---|
| 稳分区 | ≥ 100.0% | 普遍 SSS 以上 |
| 主练区 | 99.0% – 100.0% | 普遍 SS+ ~ SS |
| 挑战区 | < 99.0% | 多数只到 S / S+ |

**§4.4.1 没有全服数据时**（干净检出、新谱面）按拟合定数对照「达标所需定数」分档，容差 `0.05`；这是降级路径，返回结果里 `basis` 记为 `nominal`。

**§4.4.2 档内排序。** 有全服达成率：先按达成率降序，再按「拟合定数 − 标称定数」升序（同样好打时优先标称高、实际简单的），最后按拟合定数与曲名。无全服数据的排在有数据的后面。

**§4.4.3 去重。** 同一会话内已推荐过的曲目不重复出。去重由代码记账（`RecommendationLedger`），不依赖模型记忆。

### §4.5 理论最高 Rating

全谱面按 SSS+（100.5%）打满、AP 再 +1，再按 B15 + B35 取枠求和。
**不能**用 `50 × 最高单曲 Rating`：新曲枠池子不够深时会明显高估。

分服给值并标注来源：国服用 DXrating 的国服定数与版本口径，日服 / 国际服用 dxnet。当前快照结果：**国服 16667 / 日服 16639 / 国际服 16639**。

### §4.6 收录判定

`sheets._loc` 逐字符照抄官网：含 `cn` = 国服可玩；不含 = 国服未收录；**空 = 全服下架**。
「国服未收录」不能写成「已下架」，这是两类完全不同的状态。
补丁层 `data/patches/cn_collection.yaml` 按 `(title, type, difficulty)` 三元组增删；改完跑 `verify_dataset.py`，冲突只报告、不自动改。

## §5 刷新数据

顺序固定（与 `docs/conventions.md §2.3` 一致）：

```powershell
uv run python scripts/fetch_data_site.py     # 抓快照，校验 sha256 后落盘
uv run python scripts/make_seed.py           # 重新生成种子与 seed.lock
uv run python scripts/make_seed.py --check   # 生成物与种子自洽
uv run python scripts/verify_dataset.py      # 末行 PASS
git add data/seed                            # 种子与 lock 一起提交
```

`fetch_data_site.py` 对不上哈希会直接失败，不会写入半份数据——官网结构变了要人工看，不是自动绕过。

## §6 不变量

改数据或搬代码时，下面几条必须仍然成立，`tests/unit/` 与脚本会检查：

| 不变量 | 检查方式 |
|---|---|
| 种子解压后条数与 `seed.lock` 一致 | `scripts/make_seed.py --check` |
| 全库 1,817 曲 / 7,455 谱（快照 2026-12-04） | `scripts/verify_dataset.py` |
| 别名 5,415 条、按 `(title, alias, source)` 排序 | `tests/unit/test_seed_and_corpus.py` |
| 收录分布补丁前后一致（官网源下补丁为 no-op） | `scripts/verify_dataset.py` |
| 单曲 Rating 在边界格上逐格正确 | `tests/unit/test_rating.py` |
| B15 含上一版本与配置一致 | `tests/unit/test_b50.py` |
| 情报分层：官方层可用、第三方可整层关闭、官号不混入第三方层 | `scripts/check_intel_sources.py`；`tests/unit/test_intel_sources.py` |

## §7 分发边界与许可

- 代码 Apache-2.0；文档 CC BY 4.0；曲目 / 谱面为事实性数据，按上游来源使用；
- `data/seed`、`data/aliases`、`data/wiki`、`prompts/` 只随源码仓库分发，**不进 wheel**；
- 不包含音频、曲绘原图或游戏本体资源；曲绘只有不可还原的哈希字段；
- 百科快照保留原页面链接与许可，只作背景说明。

## §8 已知不确定项

| 条目 | 现状 | 处理方式 |
|---|---|---|
| 国服 AP 是否 +1 | 默认开启（对齐日服 CiRCLE 起口径） | 配置项 `MIRUKU_RATING_AP_BONUS`，官方确认后改默认值并在 CHANGELOG 记录 |
| 国服当前版本名 | `舞萌DX 2026 / CN1.56-F`，来自人工维护 | 换版本时同时改 `.env.example` 与本文 §4.5 |
| 百科数值与库内不一致 | 以库内为准 | 冲突记录在 `wiki_claim` 表，只对拍、不改事实表 |

最后核对：v1.0.0 · 2026-12-10
