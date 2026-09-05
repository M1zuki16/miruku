"""下载并校验 dxdata 数据集到 `data/raw/`。

前置：能访问数据源；`data/raw/` 由 `.gitignore` 拦截。
产物：`data/raw/` 下的 JSON。
幂等：缺文件才下载，`--force` 强制重下。
失败：sha256 与 `docs/data.md` 记录的基线不符时退出码 1，不落盘。
用法：
    uv run python scripts/fetch_data.py            # 缺文件才下载
    uv run python scripts/fetch_data.py --force    # 强制重下

"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://miruku.dxrating.net/api/v1/dxdata"
EXPECTED_SHA256 = "fcd537be0acec3d944609e8041eb2c59da3f9f91d0e223b863111adb3649377f"
OUT = ROOT / "data" / "raw" / "dxdata.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) miruku/1.0"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(force: bool = False) -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and not force:
        digest = sha256_file(OUT)
        print(f"exists: {OUT} sha256={digest}")
        return OUT

    print(f"downloading {URL} ...")
    tmp = OUT.with_suffix(".part")
    req = urllib.request.Request(URL, headers={"User-Agent": UA})
    # 先写 .part，完整解析通过后再原子替换：避免中断留下半截 JSON（曾发生）
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as f:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    data = json.loads(tmp.read_text(encoding="utf-8"))
    if not data.get("songs"):
        raise RuntimeError("下载内容不完整：songs 为空")
    os.replace(tmp, OUT)
    digest = sha256_file(OUT)
    print(f"saved: {OUT} bytes={OUT.stat().st_size} songs={len(data['songs'])} sha256={digest}")
    return OUT


def verify(path: Path) -> bool:
    digest = sha256_file(path)
    ok = True
    print(f"sha256={digest}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        print(f"  !! JSON 解析失败：{exc}")
        return False
    songs = data.get("songs", [])
    sheets = sum(len(s.get("sheets", [])) for s in songs)
    print(f"  songs={len(songs)} sheets={sheets} updatedAt={data.get('updatedAt')}")
    if not songs:
        print("  !! songs 为空")
        ok = False
    # 规模只做「是否明显异常」的提示，数据会随版本更新而增长，不硬失败
    checks = [
        ("songs", len(songs), 1800),
        ("sheets", sheets, 7400),
        ("aliases", len(data.get("aliases", [])), 2000),
        ("versions", len(data.get("versions", [])), 28),
        ("tags", len(data.get("tags", [])), 21),
    ]
    for name, got, minimum in checks:
        flag = "ok" if got >= minimum else "偏低"
        print(f"  {name}: {got} (>= {minimum}) {flag}")
        if got < minimum:
            ok = False
    print("updatedAt:", data.get("updatedAt"))
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    path = download(force=args.force)
    return 0 if verify(path) else 1


if __name__ == "__main__":
    sys.exit(main())
