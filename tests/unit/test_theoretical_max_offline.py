"""理论上限与检索阈值的离线回归：合成库加包内语料，不依赖 `data/miruku.db` 与 `data/raw/`。

补的是 replay 覆盖不到的部分：G75–G79 没有历史 oracle，锚点用例又依赖本机数据。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from miruku.agent.tools import ToolContext, theoretical_max_for_server
from miruku.config import RESOURCES_DIR, Settings
from miruku.store import db
from miruku.store import divingfish as df

ROOT = Path(__file__).resolve().parents[2]
# 包内规则语料（随 wheel 分发，不在仓库外），与运行时默认值同源
KB_DIR = RESOURCES_DIR / "kb"
RUL_LIB = KB_DIR


# --------------------------------------------------------------- 合成库

def _ctx() -> ToolContext:
    """合成日服库：20 张当前版本、40 张旧版、40 张更旧（B35）。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    df.init_schema(conn)

    # 三个版本：V_OLD2 更旧、V_OLD 上一版、V_CUR 最新（默认 B15 = 当前 + 上一版本）
    conn.executemany(
        "INSERT INTO versions(version, abbr, release_date) VALUES (?,?,?)",
        [
            ("V_OLD2", "old2", "2024-01-01"),
            ("V_OLD", "old", "2025-01-01"),
            ("V_CUR", "cur", "2026-01-01"),
        ],
    )
    conn.execute(
        "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
        " VALUES ('s_regular','Regular','a','POPS',120,'V_CUR',1,0,'')"
    )
    conn.execute(
        "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
        " VALUES ('s_utage','[宴]Regular','a','POPS',120,'V_CUR',1,0,'')"
    )

    def sheet(sid: str, song: str, diff: str, lv: float, ver: str, special: int = 0) -> tuple:
        return (sid, song, "dx", diff, f"{lv:g}", lv, 1000, "x", ver, "2026-01-01",
                "jp;intl;usa;cn", special, None)

    rows = []
    # 当前版本：20 张 15.0（B15 池，与上一版一起）
    for i in range(20):
        rows.append(sheet(f"cur_{i}", "s_regular", "master", 15.0, "V_CUR"))
    # 上一版本：40 张 14.0（按默认口径进 B15 池）
    for i in range(40):
        rows.append(sheet(f"old_{i}", "s_regular", "master", 14.0, "V_OLD"))
    # 更旧版本：40 张 13.0（B35 池）
    for i in range(40):
        rows.append(sheet(f"old2_{i}", "s_regular", "master", 13.0, "V_OLD2"))
    # 宴谱：15.0，必须被 is_special=0 排除
    rows.append(sheet("utage_0", "s_utage", "【宴】", 15.0, "V_CUR", special=1))
    conn.executemany(
        "INSERT INTO sheets(id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
        " note_designer, version, release_date, server_ids, is_special, internal_id)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()
    return ToolContext(conn=conn, ap_bonus=True, region_server="jp")


def _cn_ctx() -> ToolContext:
    """国服合成库：版本窗口取 cn_songs。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    conn.execute("INSERT INTO versions(version, abbr, release_date) VALUES ('V','v','2026-01-01')")

    def song(sid: str, cnver: str) -> None:
        conn.execute(
            "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (sid, sid, "a", "POPS", 120, "V", 1, 0, ""),
        )
        conn.execute("INSERT INTO cn_songs(song_id, cn_version) VALUES (?,?)", (sid, cnver))

    def sheet(sid: str, song_id: str, lv: float) -> tuple:
        return (sid, song_id, "dx", "master", f"{lv:g}", lv, 1000, "x", "V", "2026-01-01",
                "cn", 0, None)

    song("s_cn26", "CN2026")
    song("s_cn25", "CN2025")
    song("s_cn24", "CN2024")
    rows = []
    for i in range(20):
        rows.append(sheet(f"cn26_{i}", "s_cn26", 15.0))
    for i in range(20):
        rows.append(sheet(f"cn25_{i}", "s_cn25", 14.0))
    for i in range(40):
        rows.append(sheet(f"cn24_{i}", "s_cn24", 13.0))
    conn.executemany(
        "INSERT INTO sheets(id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
        " note_designer, version, release_date, server_ids, is_special, internal_id)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()
    return ToolContext(conn=conn, ap_bonus=True, region_server="cn")


#: floor(15.0 × 22.4 × 1.005) + AP 1 = 338
R15 = 338
#: floor(14.0 × 22.4 × 1.005) + AP 1 = 316
R14 = 316
#: floor(13.0 × 22.4 × 1.005) + AP 1 = 293
R13 = 293


def test_dxnet_pool_math_and_utage_exclusion() -> None:
    """上限按池子算：B15 池 60 张含上一版，宴谱不进池；两段之和等于上限。"""
    ctx = _ctx()
    out = theoretical_max_for_server(ctx, "jp")
    assert out["available"] is True
    assert out["current_version"] == "V_CUR"
    assert out["b15_pool"] == 60          # 当前 20 + 上一版 40；宴谱那张没有进池
    assert out["b35_pool"] == 40
    assert out["b15_versions"] == ["V_CUR", "V_OLD"]
    assert out["max_rating"] == 15 * R15 + 35 * R13
    assert out["b15_sum"] + out["b35_sum"] == out["max_rating"]
    assert "DXrating" in out["basis"]


def test_cn_pool_uses_cn_versions() -> None:
    """国服池子按 cn_songs 的版本窗口算，版本标签用 CN 名。"""
    ctx = _cn_ctx()
    out = theoretical_max_for_server(ctx, "cn")
    # cn_songs：CN2026 20 张 15.0 + CN2025 20 张 14.0 → B15 池 40；CN2024 40 张 13.0 → B35 池 40
    assert out["b15_pool"] == 40 and out["b35_pool"] == 40
    assert out["b15_versions"] == ["CN2025", "CN2026"]
    assert out["max_rating"] == 15 * R15 + 35 * R13
    assert "DXrating" in out["basis"]


def test_cn_falls_back_to_dxnet_when_no_cn_songs_data() -> None:
    """cn_songs 为空时回落 dxnet 并标 fallback，不直接报错。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    conn.execute("INSERT INTO versions(version, abbr, release_date) VALUES ('V','v','2026-01-01')")
    conn.execute(
        "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
        " VALUES ('s1','T','a','c',120,'V',1,0,'')"
    )
    for i in range(20):
        conn.execute(
            "INSERT INTO sheets(id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
            " note_designer, version, release_date, server_ids, is_special, internal_id)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f"a{i}", "s1", "dx", "master", "15", 15.0, 1, "x", "V", "2026-01-01",
             "cn;jp", 0, None),
        )
    conn.commit()
    out = theoretical_max_for_server(ToolContext(conn=conn, ap_bonus=True), "cn")
    assert out.get("fallback") == "cn_songs_empty"
    assert "DXrating" in out["basis"]
    assert out["max_rating"] == 15 * R15       # 只有当前版本 20 张，B15 取满 15 张


def test_no_authority_constant_16668_anywhere() -> None:
    """16668 的常量文件已删，三服都不能再算出这个值。"""
    assert not (ROOT / "data" / "official" / "ratings.yaml").exists()
    ctx = _ctx()
    for srv in ("cn", "jp", "intl"):
        assert theoretical_max_for_server(ctx, srv)["max_rating"] != 16668


def test_ap_switch_changes_result_by_one_per_sheet() -> None:
    """AP 开关每张谱影响 1 分，50 张正好差 50。"""
    ctx = _ctx()
    with_ap = theoretical_max_for_server(ctx, "jp")["max_rating"]
    ctx.ap_bonus = False
    without_ap = theoretical_max_for_server(ctx, "jp")["max_rating"]
    assert with_ap - without_ap == 50           # 50 张各 -1


# --------------------------------------------------------------- 检索阈值

HIT = ["B50 怎么算", "FC 和 AP 的区别", "宴谱算不算 Rating", "收录规则", "下架规则"]
MISS = ["量子力学", "原神", "今天天气", "帮我写代码", "红烧肉做法"]


def _index():
    """用包内规则语料建 BM25 索引。"""
    from miruku.app import KB_RULE_FILES
    from miruku.kb.bm25 import BM25Index, load_docs

    settings = Settings()
    docs = []
    for name in KB_RULE_FILES:
        p = settings.kb_source_dir / name
        if p.exists():
            docs.extend(load_docs([p]))
    if settings.kb_dir.exists():
        docs.extend(load_docs(sorted(settings.kb_dir.glob("*.md"))))
    assert docs, "KB 语料未找到（包内资源 miruku/resources/kb 应随 wheel 分发）"
    return BM25Index(docs, min_score=settings.kb_min_score, min_coverage=settings.kb_min_coverage)


@pytest.mark.skipif(not KB_DIR.exists(), reason="缺少包内规则语料 miruku/resources/kb（应随 wheel 分发）")
def test_kb_thresholds_split_hit_and_miss_offline() -> None:
    """阈值回归：该命中的 5 条要命中，该不命中的 5 条要不命中。"""
    idx = _index()
    for q in HIT:
        assert idx.search(q, k=3), f"该命中却漏了：{q}"
    for q in MISS:
        assert not idx.search(q, k=3), f"该不命中却命中了：{q}"


def test_kb_threshold_values_are_the_validated_ones() -> None:
    """阈值是当时用标注样本实测定下的默认值，配置表见 `docs/troubleshooting.md`；这里锁死防回退。"""
    s = Settings()
    assert s.kb_min_score == 3.0
    assert s.kb_min_coverage == 0.34
    assert s.max_query_chars == 200


def test_max_query_chars_does_not_truncate_real_titles() -> None:
    """200 字截断上限不能截断任何真实曲名（最长 149）与别名（123）。"""
    limit = Settings().max_query_chars
    assert limit >= 150
    from miruku.agent.tools import _clip

    assert _clip("あ" * 4000) == "あ" * limit
    assert _clip("False Amber (from the Black Bazaar)") == "False Amber (from the Black Bazaar)"

# --------------------------------------------------------------- 分服回归（2026-12-05 调研结论）

def test_cn_ignores_non_sd_dx_rows() -> None:
    """宴谱与非 SD/DX 谱面即使在 cn_songs 关联里也不计入上限。"""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    conn.execute("INSERT INTO versions(version, abbr, release_date) VALUES ('V','v','2026-01-01')")
    conn.execute(
        "INSERT INTO songs(id, title, artist, category, bpm, debut_version, is_new, is_locked, reading)"
        " VALUES ('s1','T','a','POPS',120,'V',1,0,'')"
    )
    conn.execute("INSERT INTO cn_songs(song_id, cn_version) VALUES ('s1','CN2026')")

    def row(sid: str, typ: str, lv: float, special: int) -> tuple:
        return (sid, "s1", typ, "master", f"{lv:g}", lv, 1000, "x", "V", "2026-01-01", "cn", special, None)

    conn.executemany(
        "INSERT INTO sheets(id, song_id, type, difficulty, level, jp_baseline_level, note_count,"
        " note_designer, version, release_date, server_ids, is_special, internal_id)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [row("normal", "dx", 15.0, 0), row("utage", "utage", 15.0, 1)],
    )
    conn.commit()
    out = theoretical_max_for_server(ToolContext(conn=conn, ap_bonus=True), "cn")
    assert out["b15_pool"] == 1          # 只算 SD/DX 的那 1 张
    assert out["max_rating"] == R15


def test_cn_and_jp_version_labels_come_from_their_own_sources() -> None:
    """分服版本标签各取自己来源：国服读 cn_songs，日服读 versions，不混用。"""
    cn = theoretical_max_for_server(_cn_ctx(), "cn")
    jp = theoretical_max_for_server(_ctx(), "jp")
    assert cn["current_version"] == "CN2026"
    assert jp["current_version"] == "V_CUR"
    assert cn["current_version"] != jp["current_version"]
    assert "DXrating" in cn["basis"] and "DXrating" in jp["basis"]

def test_kb_corpus_has_no_internal_field_names() -> None:
    """检索语料里不能有内部字段名，否则模型照抄会被判分器判错。

    实测事故：`data/kb/faq-rules.md` 写了 `isSpecial`，模型回答 G78 时原样输出。
    """
    banned = ("isSpecial", "internalLevelValue", "serverIds", "dsht_", "dsng_")
    # 断言对象是「模型实际能看到的索引文本」，不是快照文件原文：
    # 原文里有原始数据行，靠 bm25.sanitize_for_index 在装载时脱敏。
    idx = _index()
    hits = []
    for d in idx.docs:
        blob = f"{d.heading}\n{d.text}"
        for token in banned:
            if token in blob:
                hits.append((d.source, d.heading[:20], token))
    assert not hits, f"索引文本里仍有内部字段名：{hits[:5]}"


def test_sanitizer_covers_bundled_corpus() -> None:
    """包内语料确实含内部 ID 与字段名，脱敏后必须干净。"""
    from miruku.kb.bm25 import load_docs, sanitize_for_index

    raw = (RUL_LIB / "2-收录与下架判定规则.md").read_text(encoding="utf-8", errors="ignore")
    assert "serverIds" in raw or "dsht_" in raw          # 原文确实有
    docs = load_docs([RUL_LIB / "2-收录与下架判定规则.md"])
    blob = "\n".join(f"{d.heading}\n{d.text}" for d in docs)
    for token in ("isSpecial", "serverIds", "dsht_", "dsng_", "internalLevelValue"):
        assert token not in blob, token
    assert sanitize_for_index("见 serverIds 与 dsht_abc") == "见 收录字段 与 〈谱面ID〉"
