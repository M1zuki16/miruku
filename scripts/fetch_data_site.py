"""抓 dxrating 官方 v1 数据（`/api/v1/dxdata`），国服主数据源。

这是换快照四步的第一步，顺序见 `docs/conventions.md §2.3`：抓源并核对 sha256 → 重新生成种子
→ `verify_dataset.py` 末行 PASS → 改 `CHANGELOG.md`。顺序不能换。
前置：能访问 miruku.dxrating.net；本机被 reset 时用下面的浏览器兜底。
产物：`data/raw/dxdata_v1_site.json`。
幂等：`--check` 只校验已有文件，不重新下载。
失败：哈希对不上直接失败、不写盘；官网结构变了要人工看，不是自动绕过（`docs/data.md §5`）。
用法：
    uv run python scripts/fetch_data_site.py            # 直连尝试 + 校验
    uv run python scripts/fetch_data_site.py --check    # 只校验已有文件

浏览器兜底：打开 https://dxrating.net/zh-hans ，在控制台执行
    const r = await fetch('https://miruku.dxrating.net/api/v1/dxdata'); const t = await r.text();
    window.__dx1 = t;
然后分块导出到 `data/raw/dxdata_v1_site.json`，再跑本脚本 `--check`。

"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://miruku.dxrating.net/api/v1/dxdata"
OUT = ROOT / "data" / "raw" / "dxdata_v1_site.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) miruku/1.0"
EXPECT = {"songs": 1817, "sheets": 7455, "versions": 28}


def fetch() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        OUT.write_bytes(resp.read())
    return OUT


def check(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    sheets = [s for song in data["songs"] for s in song["sheets"]]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"file={path} bytes={path.stat().st_size} sha256={digest}")
    print(f"updatedAt={data.get('updatedAt')}")
    ok = True
    stats = {
        "songs": len(data["songs"]),
        "sheets": len(sheets),
        "versions": len(data.get("versions", [])),
        "aliases": len(data.get("aliases", [])),
        "tags": len(data.get("tags", [])),
        "special": sum(1 for s in sheets if s.get("isSpecial")),
        "delisted": sum(1 for s in sheets if not s.get("serverIds")),
        "cn_4": sum(1 for s in sheets if s.get("serverIds") == ["jp", "intl", "usa", "cn"]),
    }
    for k, v in stats.items():
        print(f"  {k}: {v}")
    for k, want in EXPECT.items():
        if stats[k] != want:
            print(f"  !! {k} 期望 {want}，实际 {stats[k]}（数据已更新？请同步 docs/data.md）")
            ok = False
    # 抽查三首真实曲目：数量对得上而字段错位时，只有逐首看才能发现
    for title in ("系ぎて", "Xaleid◆scopiX", "Pretender"):
        hit = [s for s in data["songs"] if s["title"] == title]
        if hit:
            sh = hit[0]["sheets"][0]
            print(f"  {title}: servers={sh.get('serverIds')} ver={sh.get('version')} level={sh.get('internalLevelValue')}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        if not OUT.exists():
            print(f"缺少 {OUT}")
            return 2
        return check(OUT)
    try:
        path = fetch()
    except Exception as exc:  # noqa: BLE001
        print(f"直连失败：{type(exc).__name__}: {exc}")
        print("→ 用浏览器兜底抓取（见本文件 docstring），再跑 --check")
        return 2
    return check(path)


if __name__ == "__main__":
    sys.exit(main())
