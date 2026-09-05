"""下载 CrazyKidCN 的国服曲库，作为兜底参考。

局限：只有等级（如 `11+`），没有定数、物量与分服字段；不能拿它算 Rating，也不能判断
jp/intl/usa/cn 的收录差异。算分口径见 `docs/data.md §4.1`，收录判定见 `§4.6`。
前置：能访问 GitHub；`--offline` 只体检已有文件。
产物：`data/raw/alt_maidata.json`，`.gitignore` 拦截。
幂等：已有文件时跳过下载，`--force` 才重下。
失败：下载或体检失败退出码 1，不写半截文件。
用法：
    uv run python scripts/fetch_alt_dataset.py            # 下载并体检
    uv run python scripts/fetch_alt_dataset.py --offline  # 用已有文件体检

"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://raw.githubusercontent.com/CrazyKidCN/maimaiDX-CN-songs-database/main/maidata.json"
OUT = ROOT / "data" / "raw" / "alt_maidata.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) miruku/1.0"


def fetch(force: bool = False) -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and not force:
        return OUT
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        OUT.write_bytes(resp.read())
    return OUT


def audit(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        print("!! 结构异常：期望 list")
        return 1
    fields = set(data[0].keys()) if data else set()
    print(f"songs={len(data)} bytes={path.stat().st_size}")
    print("fields:", sorted(fields))
    has_levels = any(k.startswith("dx_lev_") for k in fields)
    has_internal = any("ds" in k.lower() or "internal" in k.lower() for k in fields)
    print(f"含等级字段={has_levels} 含定数字段={has_internal}")
    if not has_internal:
        print("!! 无定数字段：只能当曲名/版本参考，不能参与 Rating 计算")

    # 与本地库的重合度（有本地库时）
    try:
        sys.path.insert(0, str(ROOT))
        from miruku.config import get_settings
        from miruku.store import db

        conn = db.connect(get_settings().db_path)
        local = {r[0] for r in conn.execute("SELECT title FROM songs")}
        alt = {s.get("title", "") for s in data}
        inter = len(local & alt)
        print(f"本地曲库={len(local)} 备用库={len(alt)} 交集={inter} 覆盖率={inter / max(1, len(local)):.1%}")
        conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"（跳过本地比对：{type(exc).__name__}）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    path = OUT if args.offline else fetch(force=args.force)
    if not path.exists():
        print(f"缺少 {path}，先联网跑一次或去掉 --offline")
        return 2
    return audit(path)


if __name__ == "__main__":
    sys.exit(main())
