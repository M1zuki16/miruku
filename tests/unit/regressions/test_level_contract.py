"""定数一致性：任何工具返回的定数都必须能被 `df_merge` 复算出来。

三层检查，新增消费方漏接就会红：静态扫描裸读、降级标注不许过期、真实库端到端复算。
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from miruku.store import df_merge, repo

ROOT = Path(__file__).resolve().parents[3]
MIRUKU = ROOT / "miruku"
DB = ROOT / "data" / "miruku.db"

MARKER = "# level-contract: fallback"
BYPASS_RE = re.compile(
    r"\bs\.internal_level\b"          # Sheet 对象裸字段
    r'|\br\["internal_level"\]'       # 原始行裸字段
    r"|\bsh\.internal_level\b"        # SQL 裸列
    r"|internal_level BETWEEN \?"
    r"|ORDER BY internal_level"
    r"|\bsheets_at_level\("           # KB 基线专用反查（要用 members_at_level / sheet_ids_in_range）
    # ── 列名改名后补的规则：新列名同样只能经由 df_merge 读，否则改名等于把检查关掉 ──
    r"|\bsh\.jp_baseline_level\b"
    r'|\br\["jp_baseline_level"\]'
    r"|\bs\.jp_baseline_level\b"
    r"|jp_baseline_level BETWEEN \?"
    r"|ORDER BY jp_baseline_level"
    r"|SELECT jp_baseline_level"
)


# --------------------------------------------------------------------------- 1. 静态检查


def _scan_bypasses(root: Path) -> list[str]:
    """扫描 root 下（`store/` 除外）的裸读，返回 `文件:行: 片段` 列表。"""
    offenders: list[str] = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        if rel.startswith("store/"):          # 存储层本身就是定数实现处
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            if not BYPASS_RE.search(line):
                continue
            window = lines[max(0, idx - 2): idx + 1]
            if any(MARKER in w for w in window):
                continue
            offenders.append(f"{rel}:{idx + 1}: {line.strip()[:100]}")
    return offenders


def test_no_direct_internal_level_reads_outside_store() -> None:
    """裸读 internal_level 必须显式标注降级理由，否则新消费方会绕过水鱼优先层。"""
    offenders = _scan_bypasses(MIRUKU)
    assert not offenders, (
        "以下位置直接读了 sheets.internal_level，必须改走 df_merge；"
        "确属降级路径请加 `" + MARKER + "` 注释说明理由：\n  " + "\n  ".join(offenders)
    )


def test_static_guard_actually_detects_violations(tmp_path) -> None:
    """这条检查本身要有效：伪造一处裸读必须被抓到，加了标注则放行。"""
    pkg = tmp_path / "agent"
    pkg.mkdir()
    (pkg / "bad.py").write_text(
        'rows = conn.execute("SELECT sh.internal_level FROM sheets sh")\n', encoding="utf-8"
    )
    caught = _scan_bypasses(tmp_path)
    assert caught and caught[0].startswith("agent/bad.py:1")

    (pkg / "bad.py").write_text(
        "# level-contract: fallback — 单元测试里的合法标注\n"
        'rows = conn.execute("SELECT sh.internal_level FROM sheets sh")\n',
        encoding="utf-8",
    )
    assert _scan_bypasses(tmp_path) == []

    # 列名改名后：新列名的裸读同样必须被抓到（否则改名等于把检查关掉）
    (pkg / "bad.py").write_text(
        'rows = conn.execute("SELECT sh.jp_baseline_level FROM sheets sh")\n', encoding="utf-8"
    )
    caught = _scan_bypasses(tmp_path)
    assert caught and caught[0].startswith("agent/bad.py:1")
    (pkg / "bad.py").write_text(
        "# level-contract: fallback — 标注后放行\n"
        'rows = conn.execute("SELECT sh.jp_baseline_level FROM sheets sh")\n',
        encoding="utf-8",
    )
    assert _scan_bypasses(tmp_path) == []


def test_fallback_markers_are_not_stale() -> None:
    """标注必须真的绑在一处裸读上；删了代码忘了删注释也算失败。"""
    stale: list[str] = []
    for path in sorted(MIRUKU.rglob("*.py")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, line in enumerate(lines):
            if MARKER not in line:
                continue
            if not any(BYPASS_RE.search(w) for w in lines[idx: idx + 4]):
                stale.append(f"{path.relative_to(MIRUKU).as_posix()}:{idx + 1}")
    assert not stale, f"这些 level-contract 标注后面没有裸读代码了：{stale}"


# --------------------------------------------------------------------------- 2. 无 df 数据


@pytest.fixture()
def kb_only(tmp_path):
    """只有 KB、没有一张 df_* 表的库，模拟新克隆与 CI。"""
    df_merge._CACHE.clear()
    conn = sqlite3.connect(tmp_path / "kb.db")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE songs (id TEXT PRIMARY KEY, title TEXT NOT NULL, artist TEXT, category TEXT, bpm REAL,
                            version TEXT, is_new INTEGER, is_locked INTEGER, reading TEXT);
        CREATE TABLE sheets (id TEXT PRIMARY KEY, song_id TEXT NOT NULL, type TEXT NOT NULL,
                             difficulty TEXT NOT NULL, level TEXT, jp_baseline_level REAL, note_count INTEGER,
                             note_designer TEXT, version TEXT, release_date TEXT, server_ids TEXT,
                             is_special INTEGER DEFAULT 0, internal_id INTEGER);
        CREATE TABLE aliases (song_id TEXT NOT NULL, name TEXT NOT NULL);
        CREATE TABLE tags (id TEXT PRIMARY KEY, name TEXT, description TEXT, group_id TEXT);
        CREATE TABLE tag_sheets (song_id TEXT, sheet_id TEXT, sheet_type TEXT, difficulty TEXT, tag_id TEXT);
        """
    )
    conn.execute("INSERT INTO songs (id, title, artist, version) VALUES ('s1','Song A','a','maimai')")
    for diff, level, internal in [("basic", "3", 3.0), ("advanced", "6", 6.0), ("expert", "9", 9.0),
                                  ("master", "12", 12.0), ("remaster", "13", 13.0)]:
        conn.execute(
            "INSERT INTO sheets (id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
            " note_designer, version, release_date, server_ids, is_special)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,0)",
            (f"s1_{diff}", "s1", "dx", diff, level, internal, 500, "-", "maimai", "2020-01-01", "jp;cn"),
        )
    conn.commit()
    yield conn
    conn.close()
    df_merge._CACHE.clear()


def test_degrades_gracefully_without_df_tables(kb_only) -> None:
    """没有水鱼表时各接口返回 None 或退回 KB 值，不抛错。"""
    from miruku.agent.tools import _level_lookup, _practice_pool, _sheet_stats

    assert df_merge.has_df(kb_only) is False
    assert df_merge.sheet_ids_in_range(kb_only, 6.0, 6.0) is None
    assert df_merge.text_distribution(kb_only, "expert") is None

    ctx = SimpleNamespace(conn=kb_only, region_server="all")
    out = _level_lookup(ctx, 9.0)              # 走 KB 基线，不崩
    assert out["count"] == 1 and out["rows"][0]["internal_level"] == 9.0

    stats = _sheet_stats(ctx, "紫谱")
    assert stats["count"] == stats["sum_of_levels"] == 1
    assert "level_distribution_delta_vs_kb" not in stats

    rows, _fb = _practice_pool(ctx, 9.0, 9.0, "", ())
    assert "expert" in [r["difficulty"] for r in rows]     # 粗筛池包含该谱面（细分档在内存里）


# --------------------------------------------------------------------------- 3. 有 df 数据


@pytest.fixture(scope="module")
def real_conn():
    """本机主库：没有库或没有水鱼数据时 skip。"""
    if not DB.exists():
        pytest.skip("缺少 data/miruku.db（先跑 uv run miruku data 建库）")
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    if not df_merge.has_df(conn):
        conn.close()
        pytest.skip("本地库未同步水鱼数据（先跑 scripts/df_sync.py all）")
    yield conn
    conn.close()


def _assert_level_matches(conn: sqlite3.Connection, sheet: dict) -> None:
    """工具返回的定数必须与 df_merge 的复算值一致。"""
    res = df_merge.resolve(conn, sheet["title"], sheet["type"].lower(), _diff_key(sheet["difficulty"]))
    assert res is not None, f"{sheet['title']} 在 df_merge 里解析不到，说明数据不一致"
    assert sheet["internal_level"] == pytest.approx(res.internal_level), (
        f"{sheet['title']} {sheet['difficulty']}: 工具返回 {sheet['internal_level']}，"
        f"df_merge 复算是 {res.internal_level}"
    )


_CN_TO_KEY = {v: k for k, v in repo.DIFFICULTY_CN.items()}


def _diff_key(label: str) -> str:
    """中文难度名映射成内部键。"""
    return _CN_TO_KEY.get(label, str(label).lower())


def test_song_detail_levels_match_merge(real_conn) -> None:
    """song_detail 里每张谱面的定数都能被 df_merge 复算出来。"""
    from miruku.agent.tools import ToolContext, _song_detail

    ctx = ToolContext(conn=real_conn)
    for title in ("前前前世", "系ぎて", "群青シグナル"):
        out = _song_detail(ctx, title)
        assert out["found"] is True
        for sheet in out["sheets"]:
            _assert_level_matches(real_conn, sheet)


def test_level_lookup_rows_match_merge(real_conn) -> None:
    """定数反查返回的行，定数都等于查询档位。"""
    from miruku.agent.tools import ToolContext, _level_lookup

    ctx = ToolContext(conn=real_conn)
    for level in (9.0, 12.5, 14.6):
        out = _level_lookup(ctx, level)
        assert out["count"] == len(out["rows"])
        for row in out["rows"]:
            assert row["internal_level"] == pytest.approx(level)
            _assert_level_matches(real_conn, row)


def test_sheet_stats_distribution_matches_merge(real_conn) -> None:
    """等级分布按解析后定数重算一遍，必须与工具一致。"""
    from miruku.agent.tools import ToolContext, _sheet_stats

    ctx = ToolContext(conn=real_conn)
    for label, key in (("绿谱", "basic"), ("紫谱", "master"), ("白谱", "remaster")):
        stats = _sheet_stats(ctx, label)
        assert stats["count"] == stats["sum_of_levels"]
        recount = df_merge.text_distribution(real_conn, key)
        assert {d["level"]: d["count"] for d in stats["level_distribution"]} == recount


def test_practice_catalog_candidates_match_merge(real_conn) -> None:
    """推荐候选的定数来源标记与 df_merge 一致。"""
    from miruku.agent.tools import ToolContext, _practice_catalog

    ctx = ToolContext(conn=real_conn)
    for rating in (3000, 7000, 12000):
        out = _practice_catalog(ctx, current_rating=rating)
        picks = [p for picks in (out.get("songs") or {}).values() for p in picks]
        assert picks, f"rating={rating} 没产出候选，检查档位/过滤条件"
        for pick in picks:
            _assert_level_matches(real_conn, pick)
            res = df_merge.resolve(real_conn, pick["title"], pick["type"].lower(), _diff_key(pick["difficulty"]))
            assert pick["level_source"] == res.source


def test_theoretical_max_still_covers_resolved_levels(real_conn) -> None:
    """上限按 KB 全库最大值算；水鱼把某张谱面抬得更高时这里必须先炸。"""
    kb_max = real_conn.execute(
        "SELECT MAX(jp_baseline_level) FROM sheets WHERE is_special = 0"
    ).fetchone()[0]
    index = df_merge.get_index(real_conn)
    resolved = [
        res.internal_level
        for res in (index.resolve_row(row) for row in index.rows)
        if res.internal_level is not None
    ]
    assert max(resolved) == pytest.approx(kb_max), (
        f"解析后最大定数 {max(resolved)} != KB 基线 {kb_max}：theoretical_max 仍按 sheets 算，需同步接入 df_merge"
    )
