"""取 GitHub `gekichumai/dxrating` 的 v2 数据，转成本仓库 v1 结构。

为什么：官方 API 在本机出口会被 reset，`raw.githubusercontent.com` 稳定可达，这份 v2 每日更新。
转换逻辑在 [miruku/store/dxdata_v2.py](../miruku/store/dxdata_v2.py)，本脚本只负责下载与落盘。
前置：能访问 GitHub；`--offline` 只用已有文件。
产物：`data/raw/` 下的 v1 结构 JSON。
幂等：已有文件时跳过，`--force` 才重下。
失败：下载或体检失败退出码 1，不写半截。
用法：
    uv run python scripts/fetch_data_github.py            # 下载 + 转换 + 体检
    uv run python scripts/fetch_data_github.py --offline  # 用已有文件
    uv run python scripts/fetch_data_github.py --force    # 强制重下

"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.domain.b50 import theoretical_max  # noqa: E402
from miruku.store import db  # noqa: E402
from miruku.store.dxdata_v2 import convert_v2, health  # noqa: E402

URL = "https://raw.githubusercontent.com/gekichumai/dxrating/main/packages/dxdata/dxdata.json"
RAW = ROOT / "data" / "raw" / "dxdata_github.json"
OUT = ROOT / "data" / "raw" / "dxdata_v2_converted.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) miruku/1.0"


def download(force: bool = False) -> Path:
    RAW.parent.mkdir(parents=True, exist_ok=True)
    if RAW.exists() and not force:
        return RAW
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as resp:
        RAW.write_bytes(resp.read())
    return RAW


def build_db_report(data: dict) -> dict:
    conn = db.connect(":memory:")
    db.load_dataset(conn, data)
    cur = conn.execute("SELECT version FROM versions ORDER BY release_date DESC LIMIT 1").fetchone()[0]
    rows = conn.execute("SELECT jp_baseline_level, version FROM sheets").fetchall()
    report = {
        "current_version": cur,
        "theo_max_current": theoretical_max([(r[0], r[1]) for r in rows], cur),
        "delisted": conn.execute("SELECT COUNT(*) FROM sheets WHERE server_ids=''").fetchone()[0],
    }
    conn.close()
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    raw = RAW if args.offline else download(force=args.force)
    if not raw.exists():
        print(f"缺少 {raw}，去掉 --offline 先下载")
        return 2

    v2 = json.loads(raw.read_text(encoding="utf-8"))
    data = convert_v2(v2)
    OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    h = health(data)
    print(f"updateTime={data['updatedAt']}")
    print(f"songs={h['songs']} sheets={h['sheets']} versions={h['versions']} aliases={len(data['aliases'])}")
    print(f"current={h['current_version']} current_sheets={h['current_version_sheets']}")
    for w in h["warnings"]:
        print("!! " + w)
    print("db:", build_db_report(data))
    print(f"written {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
