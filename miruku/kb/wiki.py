"""第三方百科快照的出处清单（`data/wiki/`，只作背景检索）。

保证：索引只收 `SOURCES.json` 里登记的文件，目录里的 README 与临时文件不会混进检索；
清单缺失或损坏时返回空列表，不阻塞启动。
不负责：这不是数值来源。定数、物量、收录、Rating、规模一律以 SQLite 为准
（`docs/data.md §2.2`）；`kb_search(scope="wiki")` 命中后要带回出处 URL 与许可，
回答里标成「百科背景」，不能当成当前数据。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

#: 清单文件名（与快照同目录）；只有出现在这里的文件才会被索引
SOURCES_FILE = "SOURCES.json"


def load_manifest(wiki_dir: Path) -> list[dict[str, Any]]:
    """读 `data/wiki/SOURCES.json`；缺失、损坏或结构不对时返回空列表（启动不因此失败）。

    只保留带 `file` 字段的行：没有文件名的行无法对应到快照，留着只会在索引阶段报错。
    """
    path = Path(wiki_dir) / SOURCES_FILE
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("sources") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and str(row.get("file") or "").strip()]


def index_files(wiki_dir: Path) -> list[Path]:
    """按清单顺序返回存在的快照文件；清单里登记但实际缺失的文件跳过，由测试检查完整性。"""
    files: list[Path] = []
    for row in load_manifest(wiki_dir):
        path = Path(wiki_dir) / str(row["file"])
        if path.is_file():
            files.append(path)
    return files


def source_meta(wiki_dir: Path) -> dict[str, dict[str, Any]]:
    """文件名 → 清单整行；`kb_search` 用它给 `source_url` 与许可字段。"""
    return {str(row["file"]): row for row in load_manifest(wiki_dir)}
