"""自有种子与别名语料：种子与 seed.lock 自洽、语料格式与排序稳定、干净检出可建库。

不依赖 `data/raw/`；规模口径见 `docs/data.md §6`。
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

from miruku.config import RESOURCES_DIR, ROOT
from miruku.store import db as store_db
from miruku.store import loader

SEED_DIR = ROOT / "data" / "seed"
SEED_PATH = SEED_DIR / "dxdata.json.gz"
LOCK_PATH = SEED_DIR / "seed.lock"
CORPUS_PATH = ROOT / "data" / "aliases" / "aliases.csv"
SUPPLEMENT = RESOURCES_DIR / "kb" / "5-alias_supplement.txt"

#: 基线规模（2026-12-06 实测；数据源变了要同步改这里）
EXPECT = {
    "songs": 1817,
    "sheets": 7455,
    "aliases": 5415,
    "versions": 28,
    "tags": 21,
}
EXPECT_CORPUS_ROWS = 5415
EXPECT_CORPUS_SOURCES = {"site", "manual-2026-11-27", "rules-5-alias-supplement"}


def _load_script(name: str):
    """按路径导入 `scripts/*.py`：scripts 不是包。"""
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_script_{name}", path)
    assert spec and spec.loader, f"无法导入脚本：{path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _seed_bytes(name: str = "dxdata.json.gz") -> bytes:
    """解压种子，文件不存在直接失败。"""
    path = SEED_DIR / name
    assert path.is_file(), f"缺少种子：{path}"
    return gzip.decompress(path.read_bytes())


def _seed_lock() -> dict:
    """读 seed.lock。"""
    assert LOCK_PATH.is_file(), f"缺少 seed.lock：{LOCK_PATH}"
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def _entry(name: str) -> dict:
    """按名字取 lock 条目，缺失即失败。"""
    entry = next((e for e in _seed_lock()["entries"] if e["name"] == name), None)
    assert entry is not None, f"seed.lock 里没有条目 {name}"
    return entry


# --------------------------------------------------------------- 种子自洽


def test_seed_files_present() -> None:
    """种子文件与 lock 都在；国服曲库条目缺了，干净检出就没有 cn_songs。"""
    assert LOCK_PATH.is_file() and LOCK_PATH.stat().st_size > 0
    lock = _seed_lock()
    names = [e["name"] for e in lock["entries"]]
    assert "dxdata.json.gz" in names, names
    assert "alt_maidata.json.gz" in names, "国服曲库条目缺失：干净检出会没有 cn_songs"
    for name in names:
        assert (SEED_DIR / name).stat().st_size > 0, name


def test_seed_sha256_and_counts_match_lock() -> None:
    """每个种子的 sha256 与计数必须与 lock 记录一致。"""
    boot = _load_script("bootstrap_data")
    for entry in _seed_lock()["entries"]:
        raw = _seed_bytes(entry["name"])
        assert hashlib.sha256(raw).hexdigest() == entry["sha256_uncompressed"], (
            f"{entry['name']} sha256 与 lock 不符"
        )
        counts = boot._counts_for(entry["target"], json.loads(raw.decode("utf-8")))
        assert counts == entry["counts"], f"{entry['name']} 计数与 lock 不符：{counts}"


def test_seed_target_matches_runtime_default() -> None:
    """种子解压目标必须就是运行时会读的路径，解到别处等于白解。"""
    from miruku.config import Settings

    settings = Settings()
    known = {
        settings.site_path.resolve(),
        settings.dxdata_path.resolve(),
        settings.alt_cn_path.resolve(),
    }
    for entry in _seed_lock()["entries"]:
        target = (ROOT / entry["target"]).resolve()
        assert target in known, (
            f"种子目标 {entry['target']} 不在运行时读取的路径里（解压出来不会被用到）"
        )


def test_make_seed_check_passes() -> None:
    """make_seed --check 的核心逻辑：种子与 lock 完全自洽。"""
    mod = _load_script("make_seed")
    assert mod.check(seed_dir=SEED_DIR) == 0


def test_bootstrap_is_idempotent_by_content(tmp_path: Path) -> None:
    """同内容重复写结果一致，且计数与 lock 对得上。"""
    mod = _load_script("bootstrap_data")
    target = tmp_path / "out.json"
    raw = _seed_bytes()
    mod._atomic_write(target, raw)
    first = target.read_bytes()
    mod._atomic_write(target, raw)
    assert target.read_bytes() == first
    assert mod._counts_for("data/raw/dxdata_v1_site.json",
                           json.loads(raw.decode("utf-8"))) == _entry("dxdata.json.gz")["counts"]


# --------------------------------------------------------------- 语料格式


def test_corpus_exists_and_has_header() -> None:
    """语料存在，表头固定为 title/alias/source/added_at/note。"""
    assert CORPUS_PATH.is_file(), f"缺少别名语料：{CORPUS_PATH}"
    with CORPUS_PATH.open(encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    assert header == ["title", "alias", "source", "added_at", "note"], header


def test_corpus_rows_and_sources() -> None:
    """语料行数与来源分布锁定：变化要同步改基线并说明原因。"""
    with CORPUS_PATH.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == EXPECT_CORPUS_ROWS, f"语料行数变了：{len(rows)}（基线 {EXPECT_CORPUS_ROWS}）"
    sources = {r["source"] for r in rows}
    assert sources == EXPECT_CORPUS_SOURCES, f"来源列变了：{sources}"
    for r in rows:
        # 曲名不做 strip：库里有曲名本身就是全角空格（`\u3000`）的真实条目
        assert r["title"] and r["alias"].strip(), f"空字段行：{r}"
        assert r["added_at"].strip(), f"缺 added_at：{r}"


def test_corpus_is_stably_sorted() -> None:
    """语料按 (title, alias, source) 排序：同输入同字节，review 才看得出加了哪行。"""
    with CORPUS_PATH.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    keys = [(r["title"], r["alias"], r["source"]) for r in rows]
    assert keys == sorted(keys), "语料未按 (title, alias, source) 排序"


def test_corpus_stats_helper_matches_file() -> None:
    """统计函数的结果与文件实际内容一致。"""
    stats = loader.alias_corpus_stats(CORPUS_PATH)
    assert sum(stats.values()) == EXPECT_CORPUS_ROWS
    assert set(stats) == EXPECT_CORPUS_SOURCES


# --------------------------------------------------------------- 建库等价


def _build_from_repo_only() -> sqlite3.Connection:
    """只用仓库内文件建库，模拟干净检出。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store_db.init_schema(conn)
    loader.load_dataset(conn, json.loads(_seed_bytes().decode("utf-8")))
    loader.load_alias_supplement(conn, SUPPLEMENT)
    loader.load_alias_corpus(conn, CORPUS_PATH)
    conn.commit()
    return conn


def test_repo_only_build_reaches_baseline_counts() -> None:
    """种子加包内语料建出的库必须与开发机基线同规模。"""
    conn = _build_from_repo_only()
    try:
        got = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("songs", "sheets", "aliases", "versions", "tags")
        }
    finally:
        conn.close()
    assert got == EXPECT, f"仓库内文件建库规模偏离基线：{got} vs {EXPECT}"


def test_alias_corpus_load_is_idempotent() -> None:
    """重复装载不再新增：唯一索引加 INSERT OR IGNORE 生效。"""
    conn = _build_from_repo_only()
    try:
        before = conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0]
        added_again = loader.load_alias_corpus(conn, CORPUS_PATH)
        after = conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0]
    finally:
        conn.close()
    assert added_again == 0, f"第二次装载仍新增 {added_again} 条（不幂等）"
    assert before == after == EXPECT["aliases"]


def test_alias_corpus_aligns_by_title_and_ignores_unknown() -> None:
    """按曲名对齐；不存在的曲名与空字段跳过，已有别名不覆盖。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store_db.init_schema(conn)
    loader.load_dataset(conn, {
        "versions": [],
        "songs": [{"id": "s1", "title": "存在曲", "artist": "a", "category": "c",
                   "bpm": 120, "version": "v", "isNew": False, "isLocked": False,
                   "reading": "", "sheets": []}],
        "aliases": [{"song_id": "s1", "name": "已有别名"}],
        "tags": [], "tagSheets": [],
    })

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "c.csv"
        p.write_text(
            "title,alias,source,added_at,note\n"
            "存在曲,新别名,site,2026-12-04,x\n"
            "存在曲,已有别名,site,2026-12-04,重复\n"
            "不存在的曲,某别名,site,2026-12-04,x\n"
            "存在曲,,site,2026-12-04,空别名\n"
            ",空曲名,site,2026-12-04,x\n",
            encoding="utf-8",
        )
        added = loader.load_alias_corpus(conn, p)
    names = {r[0] for r in conn.execute("SELECT name FROM aliases")}
    conn.close()
    assert added == 1, f"应只新增 1 条，实际 {added}"
    assert names == {"已有别名", "新别名"}, names


def test_alias_corpus_missing_file_is_noop() -> None:
    """语料缺失时返回 0 与空统计，不抛错。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store_db.init_schema(conn)
    assert loader.load_alias_corpus(conn, ROOT / "data" / "aliases" / "nope.csv") == 0
    assert loader.alias_corpus_stats(ROOT / "data" / "aliases" / "nope.csv") == {}
    conn.close()


# --------------------------------------------------------------- 合成小库（缺失输入用例共用）


def _tiny_schema() -> sqlite3.Connection:
    """只建最小 schema 的内存库。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store_db.init_schema(conn)
    loader.load_dataset(conn, {
        "versions": [],
        "songs": [
            {"id": "s1", "title": "甲曲", "artist": "a", "category": "c", "bpm": 120,
             "version": "v", "isNew": False, "isLocked": False, "reading": "", "sheets": []},
            {"id": "s2", "title": "乙曲", "artist": "a", "category": "c", "bpm": 120,
             "version": "v", "isNew": False, "isLocked": False, "reading": "", "sheets": []},
        ],
        "aliases": [{"song_id": "s1", "name": "已有"}],
        "tags": [], "tagSheets": [],
    })
    return conn


# --------------------------------------------------------------- 其它缺失输入


def test_load_cn_catalog_missing_or_wrong_shape() -> None:
    """国服曲库缺失或结构不对时返回 0，不写半截数据。"""
    conn = _tiny_schema()
    assert loader.load_cn_catalog(conn, ROOT / "data" / "raw" / "nope.json") == 0
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "alt.json"
        bad.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
        assert loader.load_cn_catalog(conn, bad) == 0
        good = Path(td) / "alt2.json"
        good.write_text(json.dumps([{"title": "甲曲", "version": "舞萌DX"}]),
                        encoding="utf-8")
        assert loader.load_cn_catalog(conn, good) == 1
    conn.close()


def test_load_alias_supplement_missing_file_is_noop() -> None:
    """补充别名文件缺失时返回 0。"""
    conn = _tiny_schema()
    assert loader.load_alias_supplement(conn, ROOT / "miruku" / "resources" / "kb" / "nope.txt") == 0
    conn.close()


# --------------------------------------------------------------- 建库只依赖仓库内文件


def test_ensure_db_needs_no_data_files_outside_repo(tmp_path: Path) -> None:
    """ensure_db 只靠仓库内文件建库；连仓库数据都拿不到时抛 FileNotFoundError，不回退到别处。"""
    from miruku.app import ensure_db
    from miruku.config import Settings

    dataset = tmp_path / "dxdata_v1_site.json"
    dataset.write_bytes(_seed_bytes())
    settings = Settings(
        _env_file=None,
        db_path=tmp_path / "miruku.db",
        site_path=dataset,                               # 只有仓库种子解出来的数据集
        dxdata_path=tmp_path / "_nope.json",
        github_path=tmp_path / "_nope_gh.json",
        v2_compact_path=tmp_path / "_nope_v2.json",
        alt_cn_path=tmp_path / "_nope_cn.json",
        patches_path=tmp_path / "_nope_patches.yaml",
        wiki_dir=tmp_path / "_nope_wiki",
        alias_corpus_path=CORPUS_PATH,
    )
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    try:
        ensure_db(conn, settings)
        got = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("songs", "sheets", "aliases")
        }
        assert got == {
            "songs": EXPECT["songs"],
            "sheets": EXPECT["sheets"],
            "aliases": EXPECT["aliases"],
        }, f"仓库内文件建库规模偏离基线：{got}"

        # 数据源全部指向不存在的文件 → 明确报错，证明它不会偷偷回退到别的地方
        empty = Settings(
            _env_file=None,
            db_path=tmp_path / "empty.db",
            site_path=tmp_path / "_none_site.json",
            dxdata_path=tmp_path / "_none_official.json",
            github_path=tmp_path / "_none_github.json",
            v2_compact_path=tmp_path / "_none_v2.json",
            alt_cn_path=tmp_path / "_none_cn.json",
            patches_path=tmp_path / "_none_patches.yaml",
            wiki_dir=tmp_path / "_none_wiki",
            alias_corpus_path=tmp_path / "_none_aliases.csv",
        )
        empty_conn = sqlite3.connect(":memory:")
        empty_conn.row_factory = sqlite3.Row
        try:
            with pytest.raises(FileNotFoundError):
                ensure_db(empty_conn, empty)
        finally:
            empty_conn.close()
    finally:
        conn.close()
