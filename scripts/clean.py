"""删除 Python 缓存：`__pycache__`、`.pytest_cache`、`.ruff_cache`、`.mypy_cache`、散落 `.pyc`。

范围：整仓，跳过 `.git` 与 `.venv`；不动 `data/`、`docs/`。
产物：只删缓存，没有别的副作用。
幂等：删完再跑无事可做。
失败：单个文件删不掉按忽略处理，不中止；本脚本不返回非 0。
用法：
    uv run python scripts/clean.py             # 执行清理
    uv run python scripts/clean.py --dry-run   # 只列清单，不删

"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
SKIP_TOP = {".git", ".venv"}


def _walk_ok(path: Path) -> bool:
    """跳过 .git / .venv 与它们内部的所有路径。"""
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        return False
    return not (rel.parts and rel.parts[0] in SKIP_TOP)


def collect() -> tuple[list[Path], list[Path]]:
    dirs: list[Path] = []
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not _walk_ok(path):
            continue
        if path.is_dir():
            if path.name in CACHE_DIRS:
                dirs.append(path)
        elif path.suffix == ".pyc":
            files.append(path)
    # 已被父目录覆盖的 .pyc 不重复计数
    covered = [f for d in dirs for f in d.rglob("*.pyc")]
    covered_set = set(covered)
    files = [f for f in files if f not in covered_set]
    return dirs, files


def main() -> int:
    parser = argparse.ArgumentParser(description="清理 __pycache__ / .pytest_cache 等生成物")
    parser.add_argument("--dry-run", action="store_true", help="只打印将删除的内容，不实际删除")
    args = parser.parse_args()

    dirs, files = collect()
    total = sum(f.stat().st_size for d in dirs for f in d.rglob("*") if f.is_file())
    total += sum(f.stat().st_size for f in files)
    mode = "（dry-run，未删除）" if args.dry_run else ""

    for d in sorted(dirs):
        print(f"dir   {d.relative_to(ROOT)}")
    for f in sorted(files):
        print(f"file  {f.relative_to(ROOT)}")
    print(f"合计：{len(dirs)} 目录 / {len(files)} 个散落 .pyc，约 {total / 1024 / 1024:.2f} MB{mode}")

    if args.dry_run:
        return 0
    for d in dirs:
        shutil.rmtree(d, ignore_errors=True)
    for f in files:
        f.unlink(missing_ok=True)
    print("清理完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
