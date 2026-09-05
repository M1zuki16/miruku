"""从 `data/seed/` 恢复 `data/raw/`：解压 → 校验 sha256 与计数 → 原子写。

为什么先校验后落盘：任一项不符就整体失败，不会留下半新半旧的数据目录，也不会让下一次运行
在坏数据上看起来成功。这是清洗后检出（clone / CI / 容器）唯一的建库入口，不联网。
前置：`data/seed/seed.lock` 与其列出的 `.json.gz` 都在，不读仓库外的东西。
产物：`data/raw/dxdata_v1_site.json`、`data/raw/alt_maidata.json`。
幂等：已存在且内容一致则跳过，`--force` 才重写。
失败：校验失败打印 FAIL、退出码 1，目标文件不动。
用法：
    uv run python scripts/bootstrap_data.py                  # 恢复全部条目
    uv run python scripts/bootstrap_data.py --verify         # 恢复后再跑 verify_dataset.py
    uv run python scripts/bootstrap_data.py --force          # 目标已存在也重写
    uv run python scripts/bootstrap_data.py --check-only     # 只校验种子，不落盘
    uv run python scripts/bootstrap_data.py --only dxdata.json.gz

"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "data" / "seed"
LOCK_NAME = "seed.lock"


def _fail(msg: str) -> int:
    print(f"FAIL: {msg}")
    return 1


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _counts_for(target_name: str, data: object) -> dict[str, int]:
    """与 `make_seed.py::_counts_for` 保持一致。"""
    if isinstance(data, list):
        return {"songs": len(data)}
    if not isinstance(data, dict):
        return {"items": 0}
    return {
        "songs": len(data.get("songs") or []),
        "sheets": sum(len(s.get("sheets") or []) for s in data.get("songs") or []),
        "aliases": len(data.get("aliases") or []),
        "versions": len(data.get("versions") or []),
        "tags": len(data.get("tags") or []),
    }


def _atomic_write(path: Path, blob: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    part.write_bytes(blob)
    os.replace(part, path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed-dir", default=str(SEED_DIR))
    ap.add_argument("--verify", action="store_true", help="恢复后跑 scripts/verify_dataset.py")
    ap.add_argument("--force", action="store_true", help="目标已存在也重写")
    ap.add_argument("--check-only", action="store_true", help="只校验种子，不落盘")
    ap.add_argument("--only", default=None, help="只恢复指定条目（种子文件名）")
    args = ap.parse_args()
    seed_dir = Path(args.seed_dir)

    lock_path = seed_dir / LOCK_NAME
    if not lock_path.exists():
        return _fail(f"缺少 {lock_path}（种子应随仓库提交，见 data/seed/README.md）")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    entries = lock.get("entries") or []
    if not entries:
        return _fail(f"{lock_path} 里没有 entries")
    if args.only:
        entries = [e for e in entries if e["name"] == args.only]
        if not entries:
            return _fail(f"lock 里没有条目 {args.only}")

    # 阶段 1：先把所有条目校验完，再落盘（避免半新半旧）
    payloads: list[tuple[dict, bytes]] = []
    for entry in entries:
        seed_path = seed_dir / entry["name"]
        if not seed_path.exists():
            return _fail(f"缺少种子文件：{seed_path}")
        raw = gzip.decompress(seed_path.read_bytes())
        got = _sha256(raw)
        if got != entry["sha256_uncompressed"]:
            return _fail(f"{entry['name']} sha256 不符：got {got}, lock {entry['sha256_uncompressed']}")
        data = json.loads(raw.decode("utf-8"))
        got_counts = _counts_for(entry["target"], data)
        bad = {k: (got_counts.get(k), v) for k, v in entry["counts"].items() if got_counts.get(k) != v}
        if bad:
            return _fail(f"{entry['name']} 计数与 lock 不符：{bad}")
        print(f"seed   = {entry['name']} ({len(raw)} bytes uncompressed)  target={entry['target']}")
        print(f"         sha256 {got[:16]}… ok  counts {json.dumps(got_counts, ensure_ascii=False)} ok")
        payloads.append((entry, raw))

    # 阶段 2：原子落盘（幂等：内容一致就跳过）
    for entry, raw in payloads:
        target = ROOT / entry["target"]
        if target.exists() and not args.force:
            if _sha256(target.read_bytes()) == _sha256(raw):
                print(f"target = {entry['target']} 已存在且一致，跳过（幂等）")
                continue
            return _fail(
                f"target 已存在但内容不同：{target}。确认要覆盖请加 --force"
                "（可能是本机抓了更新的快照，覆盖前先备份或重跑 make_seed.py）"
            )
        if args.check_only:
            print(f"target = {entry['target']}（--check-only，不落盘）")
            continue
        _atomic_write(target, raw)
        print(f"target = {entry['target']} 已写入（{len(raw)} bytes）")

    if args.verify:
        print("\n--- verify_dataset.py ---")
        rc = subprocess.call([sys.executable, str(ROOT / "scripts" / "verify_dataset.py")], cwd=ROOT)
        if rc != 0:
            return _fail(f"verify_dataset.py 返回 {rc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
