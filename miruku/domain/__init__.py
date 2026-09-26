"""领域内核：纯函数，无 IO / 无网络 / 无 LLM。

保证：只给入参就能复现结果。定数、Rating、B50、容差这些数字只在这里算，
上层不许再实现一遍，也不许「顺手加个偏移」——以前试过一次，两个入口立刻给出两个答案。
规则见 `docs/conventions.md §4.1`，算法定义见 `docs/data.md §4`。

不负责：不碰存储与网络（`miruku/store/`、`miruku/adapters/`），
不决定怎么说给用户听（`prompts/`）。
"""
