# prompts/

运行时提示词，四个文件按 `10 → 20 → 30 → 40` 顺序拼成 system prompt：

| 文件 | 写什么 | 不该写什么 |
|---|---|---|
| `10-persona.md` | 人设、能力边界、安全底线、语气 | 工具名与参数、输出格式 |
| `20-tasks.md` | 各类任务的步骤与话术 | 工具参数细节 |
| `30-tools.md` | 何时必须调、何时禁止调、失败怎么办 | 输出格式、口径长文 |
| `40-format.md` | 表格列序、数字写法、长度 | 业务规则 |

加载顺序写死在 `miruku/agent/prompts.py::load_layers()`，版本号是同一文件的 `PROMPT_VERSION`。

## 版本

改了四层文本就升版本，并在下面加一行——`scripts/check_prompt_contract.py` 会核对表首行与 `PROMPT_VERSION` 一致，缺表也算违规（`docs/prompting.md §6`）。

| 版本 | 改动 | 日期 |
|---|---|---|
| `1.0.10` | L4 数值段加「过程只转述、不自己乘」；L2/L3 去重（视频/情报/机厅/规模复用），腾出约 300 B 余量 | 2026-12-10 |

## 改的时候

1. 一条规则只写在一层。写两遍模型会挑一个执行，行为不可预测；
2. 大表（定数表、系数表）不进提示词，放工具返回值里；
3. 改完跑 `uv run python scripts/check_prompt_contract.py`，再跑回放评测；
4. 版本号与内容必须同时变，`tests/unit/test_prompt_contract.py` 会核对。

设计与流程在 [`docs/prompting.md`](../docs/prompting.md)。

最后核对：v1.0.0 · 2026-12-08
