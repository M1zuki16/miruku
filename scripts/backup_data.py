"""把 `data/raw` 的原始 JSON 快照打成带 sha256 清单的 zip。

为什么：dxdata 官方接口在本机被 reset，GitHub 源拉 9.8 MB 也不快；留一份校验过的快照，
换机器或断网也能开工。
前置：`data/raw/` 有数据（`scripts/bootstrap_data.py` 解压种子即可）。
产物：`dist/miruku-data-YYYYMMDD.zip`；`dist/` 不入库，见 `docs/conventions.md §3.4`。
幂等：每次生成新文件，不改源数据。
失败：`--verify` 发现缺失或不一致时末行 FAIL、退出码 1。
用法：
    uv run python scripts/backup_data.py           # 生成压缩包
    uv run python scripts/backup_data.py --verify  # 只校验已有包

"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
TARGETS = [
    ("data/raw/dxdata_v2_converted.json", 1_000_000),
    ("data/raw/dxdata_github.json", 1_000_000),
    ("data/raw/alt_maidata.json", 100_000),
    ("data/patches/cn_collection.yaml", 0),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build() -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    out = DIST / f"miruku-data-{stamp}.zip"
    manifest: dict[str, dict[str, object]] = {}

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel, min_size in TARGETS:
            path = ROOT / rel
            if not path.exists():
                print(f"skip（不存在）: {rel}")
                continue
            if path.stat().st_size < min_size:
                print(f"skip（太小，疑似残缺）: {rel} ({path.stat().st_size} B)")
                continue
            zf.write(path, rel)
            manifest[rel] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
            print(f"add {rel} ({path.stat().st_size} B)")
        zf.writestr("MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"\nwritten {out} ({out.stat().st_size} B, {len(manifest)} files)")
    return out


def verify(zip_path: Path) -> int:
    if not zip_path.exists():
        print(f"找不到 {zip_path}")
        return 2
    with zipfile.ZipFile(zip_path) as zf:
        manifest = json.loads(zf.read("MANIFEST.json").decode("utf-8"))
        ok = True
        for rel, meta in manifest.items():
            data = zf.read(rel)
            digest = hashlib.sha256(data).hexdigest()
            good = digest == meta["sha256"] and len(data) == meta["bytes"]
            ok = ok and good
            print(f"{'ok  ' if good else 'FAIL'} {rel} ({len(data)} B)")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        latest = sorted(DIST.glob("miruku-data-*.zip"))
        if not latest:
            print("dist/ 下没有备份包")
            return 2
        return verify(latest[-1])
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
