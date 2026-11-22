"""抓 BEMANICN 街机地图，生成机厅本地索引。

前置：能访问 map.bemanicn.com；`data/arcade/` 可写（该目录已 gitignore，不随仓库分发）。
产物：`data/arcade/arcades.json`，结构 `{"meta": {...}, "shops": [...]}`。
幂等：默认按 id 断点续抓（`--no-resume` 关闭），重跑只补缺的店。
失败：单店失败记一行并继续，不中断；限速 0.25 s/店，缺的店下次重跑会补上。
实现：走 Inertia 局部刷新（`X-Inertia-Partial-Data: shop`），每店约 7 KB，比整页 150 KB 轻。
用法：
    uv run python scripts/arcade_sync.py --limit 50     # 冒烟，只抓前 50 个 id
    uv run python scripts/arcade_sync.py                # 全量，约 3,850 店，15–20 分钟
    uv run python scripts/arcade_sync.py --ids 1,5000   # 指定店铺

"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from miruku.adapters import bemanicn  # noqa: E402

SITEMAP = bemanicn.BASE + "/sitemap.xml"
DEFAULT_INDEX = ROOT / "data" / "arcade" / "arcades.json"


def sitemap_shop_ids(timeout: float = 30.0) -> list[int]:
    req = urllib.request.Request(SITEMAP, headers={"User-Agent": bemanicn.UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml = resp.read().decode("utf-8", errors="ignore")
    ids: list[int] = []
    for loc in ET.fromstring(xml).iter():
        if not loc.tag.endswith("loc") or not loc.text:
            continue
        path = loc.text.strip()
        if "/s/" in path:
            tail = path.rsplit("/s/", 1)[-1].split("?")[0].strip("/")
            if tail.isdigit():
                ids.append(int(tail))
    return sorted(set(ids))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只抓前 N 个 id（0 = 全量）")
    ap.add_argument("--ids", default="", help="逗号分隔的店铺 id")
    ap.add_argument("--index", default=str(DEFAULT_INDEX))
    ap.add_argument("--delay", type=float, default=0.25)
    ap.add_argument("--no-resume", action="store_true", help="忽略已有索引，全量重抓")
    args = ap.parse_args()

    index_path = Path(args.index)
    index_path.parent.mkdir(parents=True, exist_ok=True)

    if args.ids.strip():
        ids = [int(x) for x in args.ids.split(",") if x.strip().isdigit()]
    else:
        ids = sitemap_shop_ids()
    if args.limit:
        ids = ids[: args.limit]
    if not ids:
        print("没有可抓的店铺 id（sitemap 解析为空）", file=sys.stderr)
        return 2

    shops: dict[int, dict] = {}
    if not args.no_resume and index_path.exists():
        for row in bemanicn.load_index(index_path):
            if row.get("id"):
                shops[int(row["id"])] = row
    todo = [i for i in ids if i not in shops]
    print(f"目标 {len(ids)} 店；已有 {len(shops)}；待抓 {len(todo)}", flush=True)

    city_names = bemanicn.load_city_names() if todo else {}
    county_names = bemanicn.load_county_names() if todo else {}

    t0 = time.perf_counter()
    ok = fail = 0
    for n, sid in enumerate(todo, 1):
        try:
            shop = bemanicn.fetch_shop(sid)
            shop = bemanicn.Shop(
                **{
                    **shop.__dict__,
                    "city": city_names.get(shop.city_code, ""),
                    "county": county_names.get(shop.county_code, ""),
                }
            )
            shops[sid] = shop.to_dict()
            ok += 1
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"  id={sid} 失败：{type(exc).__name__}", flush=True)
        if n % 25 == 0:
            print(f"  进度 {n}/{len(todo)}（成功 {ok}，失败 {fail}，"
                  f"{time.perf_counter()-t0:.0f}s）", flush=True)
            _write(index_path, shops, len(ids))
        time.sleep(args.delay)

    _write(index_path, shops, len(ids))
    maimai = sum(1 for s in shops.values() if int(s.get("maimai_count") or 0) > 0)
    print(f"完成：收录 {len(shops)} 店（其中 {maimai} 家有舞萌），"
          f"成功 {ok} / 失败 {fail}，索引：{index_path}")
    return 0


def _write(path: Path, shops: dict[int, dict], target: int) -> None:
    payload = {
        "meta": {
            "source": bemanicn.BASE,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "target": target,
            "shops": len(shops),
        },
        "shops": sorted(shops.values(), key=lambda s: int(s.get("id") or 0)),
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


if __name__ == "__main__":
    raise SystemExit(main())
