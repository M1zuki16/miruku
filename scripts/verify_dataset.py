"""用真实 dxdata 建库并跑一致性断言，末行 `PASS` / `FAIL`。

这是换快照四步的第三步，顺序见 `docs/conventions.md §2.3`。
前置：`data/seed/` 的自有种子（`scripts/bootstrap_data.py` 落盘）；没有种子时回退旧快照 `dxdata.json`。
产物：内存库，不写 `data/miruku.db`；只打印统计与结论。规模口径见 `docs/data.md §6`。
幂等：只读数据文件。
失败：缺数据文件时退出码 2；任一断言不符末行 `FAIL`、退出码 1。
用法：`uv run python scripts/verify_dataset.py`

"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.store import db  # noqa: E402

# 官网 v1 快照基线（2026-12-04 11:10 刷新，站点 v1.7.202）
EXPECT_SITE = {
    "songs": 1817,
    "sheets": 7455,
    "aliases": 2019,  # 官网 aliases[] 2,095 行，按 (song_id,name) 去重后 2,019 对
    "versions": 28,
    "tags": 21,
    "delisted": 798,
    "lv_15_0": 3,
    "lv_14_9": 13,
    "lv_14_8": 27,
    "lv_14_7_nonspecial": 22,
    "lv_14_6_nonspecial": 28,
}


def pick_source() -> Path | None:
    candidates = [
        (ROOT / "data" / "raw" / "dxdata_v1_site.json", 3_000_000),
        (ROOT / "data" / "raw" / "dxdata.json", 4_000_000),
    ]
    for path, minimum in candidates:
        if path.exists() and path.stat().st_size >= minimum:
            return path
    return None


def check_seed_lock(raw: Path) -> None:
    """若该文件是种子恢复出来的，核对 sha256 与 seed.lock 是否一致（防止手改/半截）。"""
    lock_path = ROOT / "data" / "seed" / "seed.lock"
    if not lock_path.exists():
        print("seed.lock: 不存在（跳过种子一致性检查）")
        return
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    entry = next(
        (e for e in lock.get("entries", []) if (ROOT / e.get("target", "")).resolve() == raw.resolve()),
        None,
    )
    if entry is None:
        print(f"seed.lock: 本次源 {raw.name} 不是任何种子条目的目标（跳过）")
        return
    got = hashlib.sha256(raw.read_bytes()).hexdigest()
    want = entry.get("sha256_uncompressed")
    print(f"seed.lock: {entry['name']} sha256 {'ok' if got == want else 'MISMATCH'} ({got[:16]}…)")


def main() -> int:
    raw = pick_source()
    if raw is None:
        print("缺少数据文件：先跑 scripts/bootstrap_data.py（或 scripts/fetch_data_site.py 在线抓）")
        return 2
    print(f"source={raw.name} ({raw.stat().st_size} bytes)")
    check_seed_lock(raw)
    data = json.loads(raw.read_text(encoding="utf-8"))

    conn = db.connect(":memory:")
    stats = db.load_dataset(conn, data)
    print("loaded:", stats)

    before = db.dataset_stats(conn)
    print("patched前:", {k: before[k] for k in ("cn_4", "cn_3", "delisted")})

    patches = db.load_patch_file(ROOT / "data" / "patches" / "cn_collection.yaml")
    changed = db.apply_cn_patches(conn, patches)
    after = db.dataset_stats(conn)
    print(f"patch entries={len(patches)} changed={changed}")
    print("patched后:", {k: after[k] for k in ("cn_4", "cn_3", "delisted", "special")})
    if patches and changed == 0:
        print("  note: 补丁未改变任何行 —— 源端已自带上 CN 收录，补丁可能已退役")

    expect = EXPECT_SITE
    ok = True
    for key, want in expect.items():
        got = after[key]
        flag = "ok" if got == want else "MISMATCH"
        if got != want:
            ok = False
        print(f"  {key}: {got} (expect {want}) {flag}")

    # 补丁前后收录分布：官网源已含 cn，补丁为 no-op（5393/533）。
    want_cn = (5393, 533)
    if (after["cn_4"], after["cn_3"]) != want_cn:
        ok = False
        print(f"  !! 收录分布异常: cn_4={after['cn_4']} cn_3={after['cn_3']}（期望 {want_cn}）")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
