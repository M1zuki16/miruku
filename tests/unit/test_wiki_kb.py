"""第三方百科快照：清单与磁盘一致、索引独立、`kb_search` 的 scope 行为。

约束：百科只作背景，不进 scope=rules；索引只收 SOURCES.json 登记的文件。
"""

from __future__ import annotations

import hashlib

from miruku.agent.tools import ToolContext, build_tools
from miruku.app import KB_RULE_FILES, load_kb_index, load_wiki_index
from miruku.config import Settings
from miruku.kb.bm25 import BM25Index
from miruku.kb.wiki import index_files, load_manifest, source_meta


def _wiki_ctx() -> ToolContext:
    """只带百科索引与清单的 ToolContext：kb_search 不碰连接。"""
    settings = Settings()
    return ToolContext(
        conn=None,  # type: ignore[arg-type]  # kb_search 不碰连接
        kb=load_kb_index(settings),
        wiki=load_wiki_index(settings),
        wiki_sources=source_meta(settings.wiki_dir),
    )


# --------------------------------------------------------------- 清单 / 文件


def test_manifest_covers_user_requested_sources() -> None:
    """用户指定的三个来源都要登记：fandom、moe 系列、moe 舞萌DX。"""
    rows = load_manifest(Settings().wiki_dir)
    assert len(rows) >= 3
    requested = " ".join(str(r.get("requested_url", "")) for r in rows)
    assert "maimai.fandom.com" in requested
    assert "mobile.moegirl.org.cn" in requested
    assert "moegirl.uk" in requested


def test_manifest_hash_matches_snapshot_file() -> None:
    """清单里的 sha256 与字数必须与磁盘一致，防止手改语料不更新清单。"""
    wiki_dir = Settings().wiki_dir
    rows = load_manifest(wiki_dir)
    assert rows, "data/wiki/SOURCES.json 缺失或没有 sources"
    for row in rows:
        path = wiki_dir / str(row["file"])
        assert path.is_file(), f"清单里的快照不存在：{path}"
        text = path.read_text(encoding="utf-8")
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == row["sha256"], row["file"]
        assert len(text) == row["chars"], row["file"]
        assert str(row.get("license", "")).strip(), row["file"]
        assert str(row.get("captured_url", "")).startswith("https://"), row["file"]
        assert str(row.get("fetched_at", "")).strip(), row["file"]
        # 快照头部必须带「只作背景」的使用边界
        assert "使用边界" in text[:2000], row["file"]


def test_index_only_reads_manifest_files(tmp_path) -> None:
    """索引只收清单登记的文件，README 与临时文件不混进检索。"""
    wiki_dir = Settings().wiki_dir
    assert index_files(wiki_dir) == [wiki_dir / str(r["file"]) for r in load_manifest(wiki_dir)]
    # 目录里允许有 README.md，但它不在清单里 → 不进索引
    if (wiki_dir / "README.md").exists():
        assert (wiki_dir / "README.md") not in index_files(wiki_dir)


# --------------------------------------------------------------- 索引边界


def test_wiki_index_is_separate_from_rules() -> None:
    """百科与规则语料不互相混入。"""
    settings = Settings()
    rules = load_kb_index(settings)
    wiki = load_wiki_index(settings)
    assert wiki.docs, "百科索引为空"
    rule_sources = {d.source for d in rules.docs}
    wiki_sources = {d.source for d in wiki.docs}
    assert wiki_sources == {str(r["file"]) for r in load_manifest(settings.wiki_dir)}
    assert not (rule_sources & wiki_sources), "百科与规则语料不应互相混入"
    assert not (set(KB_RULE_FILES) & wiki_sources)


def test_wiki_scope_returns_background_with_source() -> None:
    """scope=wiki 返回带来源链接与许可，并说明这是背景资料。"""
    tools = build_tools(_wiki_ctx())
    out = tools["kb_search"].handler(query="KALEIDXSCOPE 模式", scope="wiki")
    assert out["found"] is True
    assert out["corpus"] == "wiki"
    hit = out["hits"][0]
    assert "KALEIDXSCOPE" in hit["heading"]
    assert hit["source_url"].startswith("https://")
    assert hit["license"]
    assert "百科" in out["note"]


def test_default_scope_keeps_rules_behavior() -> None:
    """默认 scope=rules：命中与不命中都与新增百科之前一致。"""
    tools = build_tools(_wiki_ctx())
    hit = tools["kb_search"].handler(query="宴谱算不算 Rating")
    assert hit["found"] is True and hit["corpus"] == "rules"
    miss = tools["kb_search"].handler(query="zzzz不存在的词")
    assert miss["found"] is False


def test_invalid_scope_falls_back_to_rules() -> None:
    """非法 scope 回落 rules，不报错也不返回空。"""
    tools = build_tools(_wiki_ctx())
    out = tools["kb_search"].handler(query="B50 怎么算", scope="bogus")
    assert out["found"] is True and out["corpus"] == "rules"


def test_wiki_scope_without_install_is_honest() -> None:
    """没装百科时明确说「未安装」，不假装查过。"""
    ctx = ToolContext(conn=None, kb=BM25Index([]), wiki=BM25Index([]))  # type: ignore[arg-type]
    out = build_tools(ctx)["kb_search"].handler(query="TOUCH HOLD", scope="wiki")
    assert out["found"] is False
    assert "未安装" in out["note"]
