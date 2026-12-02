"""百科结构化入库：81 小节全覆盖、四要素齐全、幂等，数值只进 wiki_claim。"""

from __future__ import annotations

import pytest

from miruku.config import Settings
from miruku.store import db
from miruku.wiki.ingest import ARTICLE_FILES, NA_REASONS, ingest, parse_articles

KINDS = {"TERM", "MECH", "DIFF", "VER", "CLAIM", "SEC", "NA"}
SEMANTIC_TABLES = (
    "wiki_section",
    "wiki_term",
    "wiki_mechanic",
    "wiki_server_diff",
    "wiki_version_note",
    "wiki_claim",
)


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.init_schema(c)
    # 版本沿革依赖 versions 表（真实库有 28 个版本）
    c.executemany(
        "INSERT INTO versions(version, abbr, release_date) VALUES (?,?,?)",
        [("maimai", "初代", "2012-07-11"), ("GreeN", "GR", "2019-07-11"), ("MIRROR", "MR", "2026-01-01")],
    )
    c.commit()
    yield c
    c.close()


def test_plan_covers_all_81_sections() -> None:
    """81 小节逐个有处理方式，语义 / 容器 / 不适用三类合计 81。"""
    sections = parse_articles(Settings().wiki_dir)
    assert len(sections) == 81
    counts = {"语义": 0, "容器": 0, "不适用": 0}
    for sec in sections:
        kinds = {k for k in sec.plan.split("+") if k in KINDS}
        if "NA" in kinds:
            counts["不适用"] += 1
        elif kinds == {"SEC"}:
            counts["容器"] += 1
        else:
            counts["语义"] += 1
    assert counts == {"语义": 58, "容器": 10, "不适用": 13}
    assert sum(counts.values()) == 81


def test_every_na_section_has_reason() -> None:
    """标「不适用」的小节必须有理由，不能只标不解释。"""
    for sec in parse_articles(Settings().wiki_dir):
        if "NA" in sec.plan.split("+"):
            assert NA_REASONS.get((sec.article_file, sec.seq)), f"{sec.article_file}#{sec.seq} 缺理由"


def test_ingest_writes_all_seven_tables(conn) -> None:
    """七张表都要有行，任一为空说明抽取漏了。"""
    stats = ingest(conn, Settings().wiki_dir)
    assert stats["wiki_article"] == len(ARTICLE_FILES) == 3
    assert stats["wiki_section"] == 81
    for table in ("wiki_term", "wiki_mechanic", "wiki_server_diff", "wiki_version_note", "wiki_claim"):
        assert stats[table] > 0, f"{table} 没抽到行"


def test_four_elements_are_complete(conn) -> None:
    """每张语义表都有 site/source_url/license/fetched_at 四列，且无空值。"""
    ingest(conn, Settings().wiki_dir)
    for table in SEMANTIC_TABLES:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        assert set(("site", "source_url", "license", "fetched_at")) <= set(cols), table
        for col in ("site", "source_url", "license", "fetched_at"):
            missing = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {col} IS NULL OR {col} = ''"
            ).fetchone()[0]
            assert missing == 0, f"{table}.{col} 有 {missing} 行缺失"


def test_stale_only_on_time_sensitive_sections(conn) -> None:
    """只有时效性小节标 stale，新闻类在其中。"""
    ingest(conn, Settings().wiki_dir)
    stale = conn.execute("SELECT COUNT(*) FROM wiki_section WHERE stale = 1").fetchone()[0]
    assert stale == 3
    paths = [r[0] for r in conn.execute("SELECT path FROM wiki_section WHERE stale = 1")]
    assert any("最新消息" in p for p in paths)


def test_ingest_is_idempotent(conn) -> None:
    """重复入库行数不变。"""
    first = ingest(conn, Settings().wiki_dir)
    second = ingest(conn, Settings().wiki_dir)
    assert first == second
    for table, n in first.items():
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == n


def test_claims_never_touch_fact_tables(conn) -> None:
    """百科数值只进 wiki_claim，比对结果不回写主库。"""
    # df_music / df_chart 只在同步过水鱼数据后才存在，这里只断言「存在就一行不动」
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
            " AND name IN ('sheets','df_music','df_chart')"
        )
    ]
    before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    ingest(conn, Settings().wiki_dir)
    after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    assert before == after
    bad = conn.execute(
        "SELECT COUNT(*) FROM wiki_claim WHERE conflict_with NOT IN ('match','mismatch','no_counterpart')"
    ).fetchone()[0]
    assert bad == 0


def test_wiki_is_a_permanent_part_of_the_main_schema(conn) -> None:
    """wiki_* 是主库常驻表：交付脚本里不该再有 purge 入口，这条守的就是别再把它做回可选挂载。"""
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("miruku_wiki_export", root / "scripts" / "wiki_export.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)

    assert not hasattr(module, "purge"), "wiki_export 不应再提供 purge()"
    with pytest.raises(SystemExit):
        module.main(["--purge"])


def test_ensure_wiki_populates_empty_tables_and_is_idempotent(conn) -> None:
    """建库流程自带百科：空表自动灌入，第二次写 0 行。"""
    from miruku.app import ensure_wiki

    assert conn.execute("SELECT COUNT(*) FROM wiki_article").fetchone()[0] == 0
    written = ensure_wiki(conn, Settings())
    assert written > 0
    assert conn.execute("SELECT COUNT(*) FROM wiki_article").fetchone()[0] == 3
    assert conn.execute("SELECT COUNT(*) FROM wiki_section").fetchone()[0] == 81
    assert ensure_wiki(conn, Settings()) == 0   # 两次入库的统计必须一致：重灌不该把行数灌多
