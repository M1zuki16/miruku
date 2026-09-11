"""SQLite 存储层的门面：把 `schema.py` 与 `loader.py` 的公开名字集中重导出。

保证：`from miruku.store.db import X` 这条旧导入路径一直可用。所有名字都是显式重导出
（没有 `import *`），所以改名或删除会在 import 期就报错，而不是等某个调用方才炸 ——
这一点比「一个文件管所有存储细节」重要，所以门面单独留着。

不负责：本文件不含逻辑。建表与派生表写入在 `schema.py`，装载 / 补丁 / 别名 / 国服目录在
`loader.py`；要改行为去那两个文件，别在这里加中间层。

几条约定（写错了是静默错数据，先看这里）：
- `server_ids` 存**原序**字符串（`jp;intl;usa;cn`），空串 = 全服下架；
- `is_special` = 宴谱，定数反查默认排除；
- 补丁层按 `(title, type, difficulty)` 三元组打，不按曲名整体替换 —— 同名不同曲是常态。
"""

from __future__ import annotations

from miruku.domain.tolerance import FORMULA_VERSION

from .loader import (
    LoadStats,
    _loc,
    alias_corpus_stats,
    apply_cn_patches,
    backfill_server_release,
    cn_conflicts,
    dataset_stats,
    load_alias_corpus,
    load_alias_supplement,
    load_cn_catalog,
    load_dataset,
    load_patch_file,
    load_sheet_details,
    server_counts,
)
from .schema import (
    _BASE_TABLES,
    _SERVERS,
    _UPSERT_LEVEL_HISTORY,
    _UPSERT_NOTE_COUNTS,
    _UPSERT_SERVER_OVERRIDE,
    _UPSERT_SERVER_RELEASE,
    _UPSERT_TOLERANCE,
    DETAIL_TABLES,
    SCHEMA,
    SERVER_RELEASE_DEFAULT_URL,
    SERVER_RELEASE_GLOBAL_SOURCE,
    DetailRows,
    DetailStats,
    _iter_sheets,
    _LockedConnection,
    _upsert,
    collect_detail_rows,
    collect_server_release_rows,
    connect,
    detail_table_counts,
    init_schema,
)
