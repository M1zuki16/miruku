"""咪璐库：舞萌 DX 谱面与 Rating 助手。

设计原则：**数值与模型解耦**。定数、Rating、B50、推分这些数字全部由确定性 Python 代码计算，
模型只负责选工具和说话。

分层（详见 `docs/architecture.md`）：
    domain/     纯函数：无 IO、无网络、无 LLM（Rating 公式、B50、收录判定、理论上限）
    adapters/   外部 IO：水鱼 OAuth / B 站 / Web / 机厅地图
    agent/      tool-calling 编排：工具定义、四层提示词、工具循环
    store/      SQLite：装载、补丁、查询、成绩快照
    kb/         BM25 规则检索（语料在包内 resources/）
    api/ cli/   对外接口：FastAPI + Typer

数据与来源：`docs/data.md`；评测口径：`tests/golden/README.md`。
"""

__version__ = "1.0.0"
