"""编排层：工具循环、工具定义、system prompt 拼装。

保证：模型只做两件事——选工具、把工具返回值讲成人话；数字与判定都在下层算好。
不负责：算分（`miruku/domain/`）、读库与联网（`miruku/store/`、`miruku/adapters/`）。

分层与依赖方向见 `docs/architecture.md §2`，一次提问的完整链路见 §4。
"""
