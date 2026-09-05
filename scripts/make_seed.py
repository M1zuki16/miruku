"""生成可提交的自有种子：`data/seed/*.json.gz` + `data/seed/seed.lock`。

为什么：`data/raw/` 不入库，干净检出若没有种子就得依赖仓库外资料；提交种子后建库不联网。
前置：`data/raw/` 有数据（官网 v1 快照 1,817 曲 / 7,455 谱，口径见 `docs/data.md §6`）。
产物：`data/seed/<name>.json.gz` 与 `seed.lock`，每项记 target、sha256 与计数。
幂等：`gzip.GzipFile(mtime=0)`，同输入同字节；`--check` 只校验既有种子与 lock 是否自洽。
失败：计数或哈希不符时退出码非 0，不写半截种子。
提交：种子与 lock 一起提交，格式见 `docs/conventions.md §3`。
用法：
    uv run python scripts/make_seed.py            # 自动选源
    uv run python scripts/make_seed.py --check    # 只校验

"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GENERATOR_VERSION = "make_seed/2"
LOCK_NAME = "seed.lock"
DEFAULT_SEED_DIR = ROOT / "data" / "seed"

#: 曲库来源候选：(仓库相对路径, 解压目标, 最小体积)。按顺序取第一个可用的。
DATASET_CANDIDATES: tuple[tuple[str, str, int], ...] = (
    ("data/raw/dxdata_v1_site.json", "data/raw/dxdata_v1_site.json", 3_000_000),
    ("data/raw/dxdata.json", "data/raw/dxdata.json", 4_000_000),
)

#: 国服曲库（可选但强烈建议）：(仓库相对路径, 解压目标, 最小体积)
CN_CATALOG = ("data/raw/alt_maidata.json", "data/raw/alt_maidata.json", 50_000)

#: 条目名（种子文件名）→ 该条目是什么。顺序即 bootstrap 的解压顺序。
ENTRY_NAMES = {
    "dxdata_v1_site.json": "dxdata.json.gz",
    "dxdata.json": "dxdata.json.gz",
    "alt_maidata.json": "alt_maidata.json.gz",
}


def _gzip_deterministic(raw: bytes) -> bytes:
    """固定 mtime + 不写文件名，保证同输入字节相同。"""
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as gz:
        gz.write(raw)
    return buf.getvalue()


def _counts_for(target_name: str, data: object) -> dict[str, int]:
    """按文件类型给出可校验的计数（只放能稳定复算的量）。"""
    if isinstance(data, list):                       # alt_maidata.json 是数组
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


def _entry_for(source: Path, target: str, *, seed_dir: Path) -> dict:
    raw = source.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    counts = _counts_for(target, data)
    if counts.get("songs", 0) == 0:
        raise ValueError(f"{source} 里没有 songs，拒绝生成种子")
    blob = _gzip_deterministic(raw)
    name = ENTRY_NAMES.get(source.name, source.stem + ".json.gz")
    (seed_dir / name).write_bytes(blob)
    return {
        "name": name,
        "target": target,
        "source": source.resolve().relative_to(ROOT.resolve()).as_posix(),
        "source_updated_at": data.get("updatedAt") if isinstance(data, dict) else None,
        "sha256_uncompressed": hashlib.sha256(raw).hexdigest(),
        "sha256_compressed": hashlib.sha256(blob).hexdigest(),
        "bytes_uncompressed": len(raw),
        "bytes_compressed": len(blob),
        "counts": counts,
    }


def _pick_dataset(explicit: str | None) -> tuple[Path, str] | None:
    if explicit:
        p = Path(explicit) if Path(explicit).is_absolute() else ROOT / explicit
        if not p.exists():
            print(f"指定的源不存在：{p}")
            return None
        rel = p.resolve().relative_to(ROOT.resolve()).as_posix()
        target = next((t for s, t, _ in DATASET_CANDIDATES if s == rel), rel)
        return p, target
    for rel, target, minimum in DATASET_CANDIDATES:
        path = ROOT / rel
        if path.exists() and path.stat().st_size >= minimum:
            return path, target
    return None


def build(*, seed_dir: Path = DEFAULT_SEED_DIR, dataset: str | None = None) -> int:
    seed_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []

    picked = _pick_dataset(dataset)
    if picked is None:
        print("没有可用曲库数据：先跑 scripts/fetch_data_site.py（在线）或准备 dxdata_v1_site.json")
        return 2
    source, target = picked
    print(f"dataset = {source.relative_to(ROOT).as_posix()} ({source.stat().st_size} bytes)")
    entries.append(_entry_for(source, target, seed_dir=seed_dir))

    cn_path, cn_target, cn_min = CN_CATALOG
    cn = ROOT / cn_path
    if cn.exists() and cn.stat().st_size >= cn_min:
        print(f"cn      = {cn_path} ({cn.stat().st_size} bytes)")
        entries.append(_entry_for(cn, cn_target, seed_dir=seed_dir))
    else:
        print(f"cn      = 跳过（缺 {cn_path}）：国服版本维度在清洗检出里会为空")

    lock = {
        "generator_version": GENERATOR_VERSION,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "entries": entries,
    }
    lock_path = seed_dir / LOCK_NAME
    lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for e in entries:
        print(f"  {e['name']:<24} -> {e['target']:<32} {json.dumps(e['counts'], ensure_ascii=False)}")
    print(f"written {lock_path}")
    return 0


def check(*, seed_dir: Path = DEFAULT_SEED_DIR) -> int:
    """校验既有种子与 lock 自洽（CI / P6 可跑）。"""
    lock_path = seed_dir / LOCK_NAME
    if not lock_path.exists():
        print(f"缺少 {lock_path}")
        return 2
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    ok = True
    for entry in lock.get("entries", []):
        seed_path = seed_dir / entry["name"]
        if not seed_path.exists():
            ok = False
            print(f"  缺少种子文件：{seed_path}")
            continue
        raw = gzip.decompress(seed_path.read_bytes())
        got = hashlib.sha256(raw).hexdigest()
        if got != entry["sha256_uncompressed"]:
            ok = False
            print(f"  {entry['name']}: sha256 MISMATCH")
            continue
        print(f"  {entry['name']}: sha256 ok ({got[:16]}…)")
        counts = _counts_for(entry["target"], json.loads(raw.decode("utf-8")))
        for key, want in entry["counts"].items():
            flag = "ok" if counts.get(key) == want else "MISMATCH"
            if counts.get(key) != want:
                ok = False
            print(f"    {key}: {counts.get(key)} (lock {want}) {flag}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=None, help="显式指定曲库源文件（相对仓库根或绝对路径）")
    ap.add_argument("--seed-dir", default=str(DEFAULT_SEED_DIR))
    ap.add_argument("--check", action="store_true", help="只校验既有种子，不重新生成")
    args = ap.parse_args()
    seed_dir = Path(args.seed_dir)
    if args.check:
        return check(seed_dir=seed_dir)
    return build(seed_dir=seed_dir, dataset=args.source)


if __name__ == "__main__":
    sys.exit(main())
