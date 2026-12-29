# 咪璐库（Miruku）

舞萌 DX（maimai DX）的谱面与 Rating 助手：查谱、算分、配练、看情报。

版本 `1.0.0` ｜ 数据快照 `2026-12-04` ｜ Python `>= 3.11`

> 一行原则：数字只由本地代码算，模型只负责把工具返回值说成人话。
> 回答里的定数、Rating、B50 都必须能对回工具返回；对不回去就是 bug，不是「模型偶尔不准」。

![Web 界面](docs/images/webui.png)

## §1 能做什么

| 能力 | 定义 | 自己验证 |
|---|---|---|
| 查谱 | 按曲名、别名、罗马音或错字检索，给出等级、定数、物量、谱师、收录、版本和上线日 | `uv run miruku ask "系ぎて MASTER" --show-tools` |
| 单曲 Rating | `floor(定数 × 评价系数 × min(达成率, 100.5%))`，AP 再 +1 | 定义见 `docs/data.md §4.1`，测试逐格复算 |
| B50 | B15（新曲枠最高 15 张）+ B35（其余最高 35 张），求和 | `uv run miruku ask "B50 怎么算"`；定义见 `docs/data.md §4.3` |
| 配练 | 按当前 Rating 分三档，档内按全服达成率与拟合定数排序，同一会话不重复推荐 | 定义见 `docs/data.md §4.4` |
| 情报 | 版本、新曲和活动查两个 B 站官号与 maimai 官方情报站；B 站资讯 UP、百科快照属于第三方，只作补充并标注；机厅查 BEMANICN，背景知识查本地百科快照 | 引用会标来源、日期与层级；百科里的数值不采用 |
| 我的 B50 | 绑定水鱼后读本人快照，看 B15 / B35 明细 | 需要 OAuth，CI 不覆盖（见 `tests/README.md §3`） |

所有跟数字有关的代码都在 `miruku/domain/`，是不读数据库、不联网的纯函数。这条约定写在 `docs/conventions.md §4.1`，改动前先看那一条。

Web 端把当前标签页的对话存在 `sessionStorage`。刷新或意外离开后，问题、回答、富文本表格和工具状态都能恢复；还没接收完的回答会标成不完整，不会当成已完成。关闭标签页，这些记录就会清除；在「新对话」里确认后，本页记录和服务端会话会一起清空。

首页的「可以这样问」列了五个示例问题，每条都真的能发出去。它们放在一张目录纸卡上，点一下只会填进输入框，改完参数再发送；示例本身不会写进对话记录。

界面走的是「手帐精修」：深蓝桌垫上铺一张暖色纸页，成绩排成账行，侧栏底部的操作和输入坞上下沿对齐。左上角只有 **Milk** 这个标题，没有眉题、副标题、头像印章、圆环插图，也没有状态卡片。左栏用五行没有任何装饰的文字，交代服务、模型、数据、版本、地区这五项；推荐地区、访问口令和离线 Mock 开关都在「设置」里改。舞萌元素只出现在有真实数据的地方：表格里的难度色签和评级章，只根据服务端回答中真实的「难度 / 达成率」生成，不补造成绩，也不改回答原文。设计口径见 [PRODUCT.md](PRODUCT.md) 与 [DESIGN.md](DESIGN.md)。

## §2 跑起来

按顺序执行，跳过任何一步后面都会出现对不上的报错：

1. **装依赖**

   ```powershell
   uv sync
   ```

2. **恢复数据集**（从仓库里的种子解压，不联网）

   ```powershell
   uv run python scripts/bootstrap_data.py --verify
   ```

   末行必须是 `PASS`。不是 `PASS` 就停在这里，先解决——后面所有数字都以这份数据为准。

3. **起服务**

   ```powershell
   uv run uvicorn miruku.api.main:app --port 8000
   ```

   浏览器打开 <http://127.0.0.1:8000>。Web 页面必须由服务提供，直接双击 `index.html` 无法调用 API。

4. **（可选）跑一遍测试**

   ```powershell
   uv run pytest -o addopts="" -q
   ```

当前基线：**698 passed、0 skipped**。`tests/README.md §3` 记着最后一条 skip 是怎么消掉的；其中 11 条是前端重塑时新增的静态设计契约。

Windows 上可以双击 `start.cmd`：它会依次做上面 1–3 步、挑一个空闲端口、打开浏览器。端口被占用时会顺延并提示——因为「服务起来了但页面连的是旧进程」这种问题很难一眼看出来。

不配模型也能用，`--mock` 只回固定话术：

```powershell
uv run miruku ask "系ぎて MASTER 定数多少" --mock
uv run miruku eval --run --replay
```

## §3 配置

```powershell
Copy-Item .env.example .env
```

必须确认的两项：

- `MIRUKU_LLM_API_KEY` 填上（默认接口是 DeepSeek，任何 OpenAI 兼容服务都行）；
- `MIRUKU_MOCK=0`。示例默认就是 0；改成 1 只会收到固定话术，不是「配置成功」。

完整环境变量表在 `docs/troubleshooting.md §2`。水鱼相关的键只在要查自己 B50 时才需要。

## §4 命令

| 想做什么 | 命令 | 期望 |
|---|---|---|
| 问一句 | `uv run miruku ask "…" --show-tools` | 显示调用过的工具与耗时 |
| 交互式对话 | `uv run miruku chat` | — |
| 看数据规模 | `uv run miruku data` | 末行给出当前版本与理论上限 |
| 数据自检 | `uv run python scripts/verify_dataset.py` | 末行 `PASS` |
| 回放评测 | `uv run miruku eval --run --replay` | 不调模型，逐条给通过情况 |
| 真模型评测 | `uv run miruku eval --run` | 需要 key；报告写进 `reports/`（不入库） |
| 静态检查 | `uv run ruff check .` | 0 error |
| 基线与实测比对 | `uv run python scripts/check_test_baseline.py` | 末行 `PASS：基线一致` |
| 清缓存 | `uv run python scripts/clean.py` | 清 `__pycache__` 等；`reports/` 只留最近 10 组评测（`--keep-evals 0` 关掉） |

没有 make 的环境用 `.\scripts\tasks.ps1 <目标>`，目标与 `Makefile` 一一对应。

## §5 数据

快照 `2026-12-04`：**1,817 曲 / 7,455 谱 / 5,415 条别名 / 国服 1,303 首（20 个版本）**。
这些数字用 `uv run miruku data` 可以复现；数据来源、许可与分发边界见 `docs/data.md §2`、`NOTICE`。

仓库里提交的是压缩后的种子（`data/seed/`，带 sha256 锁定），`data/raw/` 与数据库不入库，删掉会在下次启动时重建。所以 clone 下来不需要下载任何东西。

## §6 设计边界

以下功能明确不做，也不在待办里：

- **查他人成绩**：工具没有身份参数，查了只会把机主成绩当成对方的；
- **改分 / 代打 / 外挂**：直接拒绝，不给替代做法；
- **用模型记忆补数据**：定数、物量、收录、版本只能来自工具返回；
- **第三方情报当结论**：B 站资讯 UP、百科快照这类第三方内容只作补充，回答里必须标「第三方，未核实」；和官方冲突时以官方为准，`MIRUKU_INTEL_THIRD_PARTY=0` 可以整层关掉；
- **通用问答 / 写代码**：超出范围，会说明不在服务范围内。

## §7 质量与已知问题

- 单测基线 698 passed、0 skipped，`ruff` 0 error。`uv run python scripts/check_test_baseline.py` 会拿这两项和实测比对（CI 里也跑这一步）：改了用例却忘改文档，或多出意料之外的 skip，会当场失败，不用等人发现；
- 浏览器这边有三套检查。`scripts/webui_conversation_check.cjs` 做隔离浏览器回归，共 59 项，覆盖对话恢复与中断保护，包括桌面明暗、390px 排版与刷新不重发、部分失败原因链、设置焦点、算式语义和舞萌评级边界表；`scripts/webui_check.cjs` 覆盖现有的富文本和错误态，共 21 项；`scripts/design_visual_check.cjs` 用真实 Edge 无头渲染核对 132 项视觉与可访问性契约，跑 1440、1024、820、390 四个宽度和明暗两套主题，检查对比度、焦点、溢出、宽表滚动与 reduced-motion。`scripts/design_compare_shots.cjs` 负责生成前后对比板。这些浏览器脚本只 mock HTTP/SSE 传输，直接读当前 `index.html`。
- 已知问题共 6 条，都在 `docs/known-issues.md`。**修了也不删**，只改状态；
- 有两件事不承诺：数据永远最新（快照有日期），模型每次措辞一致（数值一致就行）。

## §8 文档

| 想知道 | 看哪 |
|---|---|
| 产品定位、口吻与边界 | [PRODUCT.md](PRODUCT.md) |
| 视觉 token、组件状态与响应式规范 | [DESIGN.md](DESIGN.md) |
| 代码分层、改动放哪 | `docs/architecture.md` |
| 数据来源、算分定义、边界情况 | `docs/data.md` |
| 提示词怎么分层、怎么改 | `docs/prompting.md` |
| 跑不起来、报错、配置 | `docs/troubleshooting.md` |
| 提交 / 版本 / 文档规则 | `docs/conventions.md` |
| 已知问题 | `docs/known-issues.md` |
| 每个版本改了什么 | `CHANGELOG.md` |

## §9 规则与检查清单

提交格式、粒度、版本规则都在 `docs/conventions.md §2–§3`。我提交前固定跑这五条，顺序不变：

```powershell
uv run ruff check .
uv run pytest -o addopts="" -q
uv run python scripts/verify_dataset.py
uv run python scripts/check_links.py
uv run python scripts/check_prompt_contract.py
```

改到提示词还要加 `uv run miruku eval --run --replay`。

## §10 授权

代码 Apache-2.0（见 `LICENSE`），文档 CC BY 4.0。第三方数据来源、依赖许可与百科快照的署名在 `NOTICE`。

个人非商业项目，按现状提供。数据可能有误，以官方为准。「舞萌 DX」「maimai DX」是 SEGA 的商标，本项目与其无隶属关系。

最后核对：v1.0.0 · 2026-12-10
