"""结构化百科检索：术语 / 机制 / 分服差异 / 版本沿革。

保证：返回结构与 `kb_search` 的命中同构（source / text / heading …），因此不新增返回 key，
上层不用为百科单独写一套渲染。排序是覆盖率降序、同覆盖率按标题升序，同一份库每次结果一致。

不负责：不返回任何数值断言。定数、物量、收录、Rating 一律走数据库与工具，
`wiki_claim` 只用于对照文本，不进这里（`docs/data.md §2.2`）。
与 `miruku/kb/bm25.py` 的分工：BM25 检索**原文切片**，适合「哪一节提到过 X」；
本模块检索**已结构化的事实行**，适合「X 是什么 / 国服和日服差在哪」。
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..kb.bm25 import _CJK, tokenize

#: (表, 标签, 名称列, 正文列)。标签只用于拼 `heading`，不参与匹配。
_STRUCTURED: tuple[tuple[str, str, str, str], ...] = (
    ("wiki_term", "术语", "term", "definition"),
    ("wiki_mechanic", "机制", "name", "description"),
    ("wiki_server_diff", "分服差异", "dimension", "summary"),
    ("wiki_version_note", "版本沿革", "version", "note"),
)

#: 覆盖率下限：查询里有信息量的 token 至少命中这么多才算「查到了」。
#: 0.34 约等于三分之一，低到能容忍问法不同，高到不会把「只撞上一个词」当命中。
MIN_COVERAGE = 0.34


def _informative(tokens: list[str]) -> set[str]:
    # 单字中文与单字母英文一律丢掉：它们几乎命中所有行，只会稀释覆盖率。
    # 双字中文保留，因为术语本身就以双字词为主。
    out: set[str] = set()
    for t in tokens:
        if not t:
            continue
        if _CJK.match(t):
            if len(t) == 2:
                out.add(t)
        elif len(t) >= 2:
            out.add(t)
    return out


def tables_present(conn: sqlite3.Connection) -> bool:
    """百科表在不在。干净检出或 CI 没有百科数据，回答是 False，不是报错。"""
    row = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='wiki_section'"
    ).fetchone()
    return bool(row and row[0])


def search(conn: sqlite3.Connection, query: str, k: int = 5) -> list[dict[str, Any]]:
    """按 token 覆盖率检索结构化百科行；没有命中返回 []。

    没建百科表、查询里没有信息量 token、某张表结构不符，三种情况都返回空列表而不是抛错 ——
    百科是背景信息，查不到就不提，不该让一次问答复失败。
    `text` 截到 600 字：行本身就是结论句，再长也只是堆砌。
    """
    if not tables_present(conn):
        return []
    wanted = _informative(tokenize(query))
    if not wanted:
        return []
    hits: list[tuple[float, dict[str, Any]]] = []
    for table, label, name_col, text_col in _STRUCTURED:
        try:
            rows = conn.execute(
                f"SELECT t.{name_col} AS name, t.{text_col} AS body,"
                f"       t.site AS site, t.source_url AS source_url, t.license AS license,"
                f"       s.path AS path, a.file AS file, a.title AS article_title"
                f"  FROM {table} t"
                f"  JOIN wiki_section s ON s.section_id = t.section_id"
                f"  JOIN wiki_article a ON a.article_id = s.article_id"
            ).fetchall()
        except sqlite3.Error:
            # 某张表缺列时整张跳过，其余三张照常检索。
            continue
        for r in rows:
            blob = str(r["name"] or "") + " " + str(r["body"] or "") + " " + str(r["path"] or "")
            have = _informative(tokenize(blob))
            if not have:
                continue
            coverage = len(wanted & have) / len(wanted)
            if coverage < MIN_COVERAGE:
                continue
            hits.append(
                (
                    coverage,
                    {
                        "source": r["file"],
                        "source_title": r["article_title"],
                        "source_url": r["source_url"],
                        "license": r["license"],
                        "heading": f"{label} · {r['name']}（{r['path']}）",
                        "text": str(r["body"] or "")[:600],
                        "score": round(coverage, 3),
                    },
                )
            )
    hits.sort(key=lambda x: (-x[0], x[1]["heading"]))
    return [hit for _score, hit in hits[:k]]
