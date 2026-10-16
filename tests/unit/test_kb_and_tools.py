"""BM25 检索与工具层：分词、排序、工具返回形状、别名自动解析。

用内存库，不联网。
"""

from __future__ import annotations

import pytest

from miruku.agent import tools as tools_mod
from miruku.kb.bm25 import BM25Index, Doc, load_docs, tokenize
from miruku.store import db

DOCS = [
    Doc("d1#收录#0", "2-收录与下架判定规则.md", "收录与下架判定规则",
        "只有整格恰好是 - 才是全服下架。不含 cn 只是国服没有收录，不是下架。"),
    Doc("d2#B50#0", "3-修订说明v2.0.md", "B50 修订",
        "B15 只取当前版本新增谱面最好的 15 张，B35 取其余旧版本最好的 35 张。"),
    Doc("d3#宴谱#0", "6-high_freq_qa.txt", "高频问答",
        "宴谱不计 Rating，也不计入 B50。"),
]


def test_tokenize_mixes_cjk_bigrams_and_latin() -> None:
    """中英混排要切开：拉丁词整体成一个 token，中文按二元组切。"""
    toks = tokenize("B15 只取当前版本")
    assert "b15" in toks
    assert "当前" in toks


def test_bm25_ranks_relevant_doc_first() -> None:
    """BM25 把命中查询词的条目排在前面。"""
    idx = BM25Index(DOCS)
    hits = idx.search("不含 cn 是不是下架", k=2)
    assert hits, "应当命中"
    assert hits[0][0].id.startswith("d1")


def test_bm25_b50_query() -> None:
    """问 B50 时命中的是讲 B50 的那条，不是别的段落。"""
    idx = BM25Index(DOCS)
    hits = idx.search("B15 B35 怎么算", k=1)
    assert hits and hits[0][0].id.startswith("d2")


def test_load_docs_splits_by_heading(tmp_path) -> None:
    """Markdown 按标题切成条目，标题本身保留。"""
    p = tmp_path / "doc.md"
    p.write_text("# 一\n内容一\n## 二\n内容二\n", encoding="utf-8")
    docs = load_docs([p])
    assert len(docs) == 2
    assert docs[0].heading == "一"


@pytest.fixture()
def ctx():
    from tests.unit.test_store import MINI

    conn = db.connect(":memory:")
    db.load_dataset(conn, MINI)
    yield tools_mod.ToolContext(conn=conn, kb=BM25Index(DOCS))
    conn.close()


def test_tool_song_detail(ctx) -> None:
    """song_detail 回出定数与分服覆盖，字段名与库一致。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["song_detail"].handler(title="系ぎて", difficulty="紫谱")
    assert out["found"] is True
    assert out["sheets"][0]["internal_level"] == 14.7
    assert out["sheets"][0]["servers"] == "jp;intl;usa"


def test_tool_song_detail_not_found_suggests(ctx) -> None:
    """查不到曲时给候选，不只回一个 found=false。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["song_detail"].handler(title="完全不存在的曲子xyz")
    assert out["found"] is False
    assert "candidates" in out


def test_tool_level_lookup_full(ctx) -> None:
    """定数反查的 count 必须等于 rows 长度。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["level_lookup"].handler(internal_level=14.8)
    assert out["count"] == len(out["rows"]) == 1


def test_tool_calc_rating_matches_domain(ctx) -> None:
    """工具层算分复用领域函数：13.7 / SSS / 100.3% 得 296，公式串里也带 296。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["calc_single_rating"].handler(internal_level=13.7, achievement_percent=100.3)
    assert out["rating"] == 296
    assert "296" in out["formula"]


def test_tool_practice_plan(ctx) -> None:
    """practice_plan 固定三档，分档写进 plan_text。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["practice_catalog"].handler(current_rating=7000)
    assert out["target_rating"] == 7500
    assert [t["name"] for t in out["tiers"]] == ["稳分区", "主练区", "挑战区"]
    assert "稳分区" in out["plan_text"]


def test_tool_search_songs(ctx) -> None:
    """模糊查歌首选命中 QZKago Requiem。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["search_songs"].handler(keyword="白茄子")
    assert out["found"] is True
    assert out["candidates"][0]["title"] == "QZKago Requiem"


def test_tool_kb_search(ctx) -> None:
    """规则检索能命中条目。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["kb_search"].handler(query="宴谱算不算 Rating")
    assert out["found"] is True


def test_openai_tool_specs_shape(ctx) -> None:
    """工具声明符合 OpenAI function 形状，模型侧才能注册。"""
    specs = tools_mod.openai_tools(tools_mod.build_tools(ctx))
    assert specs[0]["type"] == "function"
    assert "name" in specs[0]["function"]

def test_song_detail_resolves_alias_automatically(ctx) -> None:
    """拿别名或梗名查详情要自动解析，不能回 found=false。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["song_detail"].handler(title="白茄子")
    assert out["found"] is True
    assert out["title"] == "QZKago Requiem"
    assert out.get("resolved_from_alias") == "QZKago Requiem"


def test_song_detail_marks_unsigned_designer(ctx) -> None:
    """谱师为「-」时输出「无署名」，避免模型说成没检索到。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["song_detail"].handler(title="Pretender")
    assert out["found"] is True
    assert out["sheets"][0]["note_designer"] == "无署名"

def test_search_limit_is_clamped(ctx) -> None:
    """limit 有硬上限：模型传超大值不能拖垮检索。"""
    tools = tools_mod.build_tools(ctx)
    out = tools["search_songs"].handler(keyword="系ぎて", limit=999)
    assert len(out["candidates"]) <= 20
