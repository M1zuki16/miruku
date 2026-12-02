"""结构化百科检索：`wiki_repo` 与 `kb_search` 的结构化分支。"""

from __future__ import annotations

import sqlite3

import pytest

from miruku.agent.tools import ToolContext, build_tools
from miruku.app import load_kb_index, load_wiki_index
from miruku.config import Settings
from miruku.kb.bm25 import BM25Index
from miruku.kb.wiki import source_meta
from miruku.store import db, wiki_repo
from miruku.wiki.ingest import ingest


@pytest.fixture()
def conn():
    c = db.connect(":memory:")
    db.init_schema(c)
    c.executemany(
        "INSERT INTO versions(version, abbr, release_date) VALUES (?,?,?)",
        [("maimai", "初代", "2012-07-11"), ("GriFFon", "GF", "2026-01-01")],
    )
    c.commit()
    ingest(c, Settings().wiki_dir)
    yield c
    c.close()


def _ctx(conn) -> ToolContext:
    """带库、规则索引与百科索引的 ToolContext。"""
    settings = Settings()
    return ToolContext(
        conn=conn,
        kb=load_kb_index(settings),
        wiki=load_wiki_index(settings),
        wiki_sources=source_meta(settings.wiki_dir),
    )


def test_search_finds_mechanic(conn) -> None:
    """结构化检索能命中机制条目，返回固定七项字段。"""
    hits = wiki_repo.search(conn, "完美挑战", k=5)
    assert hits, "结构化检索没命中「完美挑战」"
    hit = hits[0]
    assert set(hit) == {"source", "source_title", "source_url", "license", "heading", "text", "score"}
    assert "机制" in hit["heading"]
    assert hit["source_url"].startswith("https://")
    assert hit["license"]


def test_search_finds_term(conn) -> None:
    """术语条目也能命中。"""
    hits = wiki_repo.search(conn, "判定 GREAT GOOD", k=5)
    assert hits
    assert any("术语" in h["heading"] or "机制" in h["heading"] for h in hits)


def test_search_returns_empty_for_nonsense(conn) -> None:
    """查不到时返回空列表，不给近似项。"""
    assert wiki_repo.search(conn, "量子力学 zzzz", k=5) == []


def test_search_without_tables(tmp_path) -> None:
    """表不存在时 tables_present 为假且检索返回空，不抛错。"""
    bare = sqlite3.connect(tmp_path / "bare.db")
    assert wiki_repo.tables_present(bare) is False
    assert wiki_repo.search(bare, "完美挑战") == []
    bare.close()


def test_kb_search_uses_structured_hits(conn) -> None:
    """kb_search 走结构化分支时字段完整，并在 note 里说明数值不作数。"""
    tools = build_tools(_ctx(conn))
    out = tools["kb_search"].handler(query="完美挑战是什么", scope="wiki")
    assert out["found"] is True
    assert out["corpus"] == "wiki"
    # note 说明「可作非数值事实」，同时仍然拦住数值
    assert "非数值" in out["note"]
    assert "数值" in out["note"]
    # 返回 key 不变
    assert set(out["hits"][0]) == {
        "source",
        "source_title",
        "source_url",
        "license",
        "heading",
        "text",
        "score",
    }


def test_kb_search_falls_back_to_bm25(conn) -> None:
    """结构化查不到时回落原文 BM25，不能变成 found=false。"""
    ctx = ToolContext(conn=conn, kb=BM25Index([]), wiki=load_wiki_index(Settings()))
    out = build_tools(ctx)["kb_search"].handler(query="KALEIDXSCOPE 模式", scope="wiki")
    assert out["found"] is True and out["corpus"] == "wiki"


def test_kb_search_rules_scope_untouched(conn) -> None:
    """scope=rules 时仍走规则语料。"""
    out = build_tools(_ctx(conn))["kb_search"].handler(query="宴谱算不算 Rating")
    assert out["corpus"] == "rules"
