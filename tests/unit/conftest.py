"""共享夹具：判断本机有没有完整的官网 v1 快照，没有就让依赖它的用例 skip。

快照由 `scripts/bootstrap_data.py` 从 `data/seed/` 解压到 `data/raw/`，不联网、
不建库。数据来源与快照日期见 `docs/data.md §2`。
"""

from __future__ import annotations

import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SITE_DATASET = ROOT / "data" / "raw" / "dxdata_v1_site.json"


@pytest.fixture(scope="session")
def full_local_dataset() -> None:
    """依赖完整官网 v1 快照的用例（曲库 1817 / 国服目录 / 标签样本）。

    缺文件时整组 skip 而不是用半套数据跑绿：1817 与 7455 这类断言只有全量数据才有意义。
    """
    if not SITE_DATASET.exists():
        pytest.skip(
            "缺少 data/raw/dxdata_v1_site.json：跑 `uv run python scripts/bootstrap_data.py` 从自有种子恢复"
        )
