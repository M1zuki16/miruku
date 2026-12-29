# tests/

测试按被测范围分层，不按轮次、不按报告编号。本文件只描述这个目录本身。

```
tests/
├── unit/             # 一个文件对一个被测模块；内存库 + 夹具，不联网
│   └── regressions/  # 跨模块回归：隐私与脱敏、鉴权兜底、并发、定数一致性
└── golden/           # 评测用例：题源 questions-v2.json + 生成的 8 个 yaml
```

## 怎么跑

```powershell
uv run pytest -o addopts="" -q            # 全量，约 1 分钟
uv run pytest tests/unit/test_store.py -q # 单个文件
uv run pytest -o addopts="" -q -k b50     # 按名字筛
uv run pytest --cov=miruku --cov-report=term-missing
uv run miruku eval --run --replay         # 评测回放，不调模型
```

`-o addopts=""` 覆盖 `pyproject.toml` 里的默认参数，否则命令行的 `-q` 与默认值叠在一起，
排查单条用例时输出不好读。

## 加测试放哪

- 领域纯函数 → `tests/unit/test_<模块>.py`，构造内存数据，不碰网络与 DB 文件；
- 存储与装载 → 同上，用 `sqlite3.connect(":memory:")`；需要派生表时调对应的 `db.*`；
- 工具、HTTP、CLI → `test_kb_and_tools.py`、`test_api*.py`、`test_cli.py`；
- 隐私、脱敏、鉴权兜底、并发这类跨模块行为 → `tests/unit/regressions/`，一个文件一类；
- 数据与语料基线（曲数、谱数、别名来源）→ `test_seed_and_corpus.py`；
- 公共夹具只放 `tests/unit/conftest.py`（`full_local_dataset`），其余 helper 留在各自文件。

命名用被测对象。每个用例的 docstring 写清它在守哪条不变量，不写「测试 X 功能正常」——
后者在改动时提供不了任何判断依据。

## skip 的实际情况

当前全量跑 **0 条 skip**（698 passed；其中 `tests/unit/test_index_static.py` 23 条，含前端重塑新增的 11 条静态设计契约）。

最后一条是 `tests/unit/test_app_integration.py::test_b50_summary_uses_snapshot`：它原先按「本机没有水鱼成绩快照」跳过，但那个夹具用的是临时库，`df_player_snapshot` 永远为空——skip 条件和本机有没有同步过无关，`rating_total == b15_sum + b35_sum` 这条恒等式在 CI 里从来没被执行过。现在用例自己写一份最小快照（3 张 `is_new` + 3 张旧曲，外加对应的 `df_music` 行），前置由仓库内代码满足。

其余跳过来自数据相关的 `skipif` 标记，本机数据齐时不触发；干净检出上会多几条：

- 缺 `data/raw/dxdata_v1_site.json` → `uv run python scripts/bootstrap_data.py`（解压仓库内种子，不联网）；
- 缺 `data/miruku.db` → `uv run miruku data`；
- 缺水鱼数据（`df_music` / `df_chart_stat`）→ 先 `uv run python scripts/df_authcode_bind.py`，
  再 `uv run python scripts/df_sync.py all`；
- 缺包内规则语料 `miruku/resources/kb` → 安装时资源没随 wheel 落地，重装。

skip 不是失败，但也不该长期存在：能靠仓库内文件满足的前置，优先写进 `conftest.py` 的夹具。

## 写测试时的三条约束

- 断言钉行为与数字，不钉实现细节：改实现不该连带改测试；
- 边界用例要能说清边界在哪（取整方向、上下限、空输入、单元素、同名、分服差异）；
- `# level-contract: fallback` 这类标注由 `tests/unit/regressions/test_level_contract.py` 校验，
  必须紧跟一处裸读；删代码时把标注一起删，否则会被判定为过期标注。

最后核对：v1.0.0 · 2026-12-10
