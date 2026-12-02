"""第三方百科的结构化入库。

只做规则抽取，不调用任何模型：同一份快照 + 同一版规则，永远得到同一批行。
数值断言只进 `wiki_claim`，不写回 `sheets` / `df_*` / `domain`（`docs/data.md §2.2`）。
"""

from __future__ import annotations

from .ingest import SECTION_PLAN, ingest, parse_articles

__all__ = ["SECTION_PLAN", "ingest", "parse_articles"]
