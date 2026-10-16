"""BM25 检索，纯 Python，无第三方依赖。

只服务规则类语料；曲目、谱面、统计这些结构化数据一律走 SQL，不从文本里检索。
保证：同一份语料与同一份查询，命中结果稳定可复现；低于阈值就返回空，不硬凑一条。
不负责：不判断答案对不对、不改写语料、不合并百科与规则两路结果（调用方分开用）。

为什么不用向量库：语料只有几十 KB，BM25 加阈值已经够用，还能解释「为什么这条命中」；
向量检索要多一层依赖和一份索引文件（`docs/conventions.md §6.2`）。

`Retriever` 这层抽象留着，换检索实现时只替换它。
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

_LATIN = re.compile(r"[a-z0-9]+")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_HEADING = re.compile(r"^(#{1,4})\s+(.*)$")

#: 索引前把内部字段名与内部 ID 换成中文占位。
#: 原因：包内规则语料 `miruku/resources/kb/2-收录与下架判定规则.md`、`5-alias_supplement.txt`
#: 里留着原始数据行（`dsht_…|dsng_…|…`）与 `serverIds` 之类的字段名。这些一旦被检索命中，
#: 模型可能原样复述，而 L1/L4 与判分器都把它们列为禁止痕迹（2026-12-05 实测事故：`isSpecial`）。
#: 语料按事实原样保留，所以在**装载时**脱敏，模型可见文本里不出现。
_INDEX_SANITIZE: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bdsht_[a-z0-9]+"), "〈谱面ID〉"),
    (re.compile(r"\bdsng_[a-z0-9]+"), "〈曲目ID〉"),
    (re.compile(r"serverIds"), "收录字段"),
    (re.compile(r"internalLevelValue"), "定数"),
    (re.compile(r"isSpecial"), "特殊谱标记"),
)


def sanitize_for_index(text: str) -> str:
    """把内部字段名/内部 ID 换成中文占位（供 BM25 语料使用）。"""
    out = str(text or "")
    for pat, repl in _INDEX_SANITIZE:
        out = pat.sub(repl, out)
    return out


def tokenize(text: str) -> list[str]:
    """拉丁词 + 中文二元组 + 单字。中文不分词，bigram 近似足够规则语料用。"""
    text = text.lower()
    tokens = _LATIN.findall(text)
    chars = [c for c in text if _CJK.match(c)]
    tokens.extend(chars[i] + chars[i + 1] for i in range(len(chars) - 1))
    tokens.extend(chars)  # 单字也留一份：短查询只有一两个字时，二元组可能一个都凑不出
    return tokens


@dataclass(frozen=True)
class Doc:
    id: str
    source: str
    heading: str
    text: str


class Retriever(Protocol):  # pragma: no cover - 接口
    def search(self, query: str, k: int = 5) -> list[tuple[Doc, float]]: ...


class BM25Index:
    """一份语料的内存索引；构造时算 idf，检索只读。"""

    def __init__(
        self,
        docs: Sequence[Doc],
        k1: float = 1.5,
        b: float = 0.75,
        *,
        min_score: float = 1.5,
        min_coverage: float = 0.34,
    ) -> None:
        self.docs = list(docs)
        self.k1, self.b = k1, b
        #: 低于该绝对分视为「没命中」（避免任意中文都返回 found=true）
        self.min_score = min_score
        #: 查询 token 在文档里的覆盖率下限
        self.min_coverage = min_coverage
        # 标题必须一起进索引：`load_docs` 把 `## 标题` 切出去后，正文里就没有标题词了，
        # 而用户提问用的恰恰是标题词（「B50 怎么算」「宴谱算不算 Rating」）
        self._tokens = [tokenize(f"{d.heading} {d.text}") for d in self.docs]
        self._lens = [len(t) for t in self._tokens]
        self._avgdl = (sum(self._lens) / len(self._lens)) if self._lens else 0.0
        df: dict[str, int] = {}
        for toks in self._tokens:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        n = len(self.docs)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def search(self, query: str, k: int = 5) -> list[tuple[Doc, float]]:
        q = tokenize(query)
        scores: list[tuple[int, float]] = []
        for i, toks in enumerate(self._tokens):
            tf: dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            score = 0.0
            for t in q:
                if t not in tf:
                    continue
                f = tf[t]
                denom = f + self.k1 * (1 - self.b + self.b * self._lens[i] / (self._avgdl or 1))
                score += self._idf.get(t, 0.0) * f * (self.k1 + 1) / denom
            if score > 0:
                scores.append((i, score))
        scores.sort(key=lambda x: -x[1])
        if not scores:
            return []
        # 没有阈值时 BM25 对任何中文查询都会命中若干文档（单字 token 太泛），
        # `kb_search('量子力学')` 也会 found=true。所以两道门：绝对分 ≥ min_score，
        # 且覆盖率（命中的查询 token 占比）≥ min_coverage。返回时再按 min_score * 0.5 收尾，
        # 让同一份答案里不会出现分数差一个量级的条目。
        best = scores[0][1]
        top = scores[0][0]
        covered = self._coverage(q, self._tokens[top])
        if best < self.min_score or covered < self.min_coverage:
            return []
        return [(self.docs[i], s) for i, s in scores[:k] if s >= self.min_score * 0.5]

    @staticmethod
    def _informative(query_tokens: Sequence[str]) -> set[str]:
        """只留有信息量的 token：拉丁词（≥2 字符）与中文二元组。

        单字中文（怎 / 么 / 的 / 算）几乎每篇都有，留着会把覆盖率算得虚高，把「不相关」判成「相关」。
        """
        out: set[str] = set()
        for t in query_tokens:
            if not t:
                continue
            if _CJK.match(t):
                if len(t) == 2:      # 二元组
                    out.add(t)
            elif len(t) >= 2:        # 拉丁词
                out.add(t)
        return out

    @classmethod
    def _coverage(cls, query_tokens: Sequence[str], doc_tokens: Sequence[str]) -> float:
        """查询里的**有信息量 token** 有多少比例真的出现在该文档里。"""
        qs = cls._informative(query_tokens)
        if not qs:
            return 1.0
        doc = set(doc_tokens)
        return len(qs & doc) / len(qs)


def load_docs(paths: Iterable[Path], chunk_chars: int = 900) -> list[Doc]:
    """按标题切段，单段超过 `chunk_chars` 再按长度切；不存在的路径直接跳过，不报错。

    中文文档的标题以 `##` / `###` 为主，所以分节边界就取这两级。
    """
    docs: list[Doc] = []
    for path in paths:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        heading = path.stem
        buf: list[str] = []
        for line in text.splitlines():
            m = _HEADING.match(line.strip())
            if m:
                if buf:
                    docs.extend(_chunks(path.name, heading, "\n".join(buf), chunk_chars))
                    buf = []
                heading = m.group(2).strip()
                continue
            buf.append(line)
        if buf:
            docs.extend(_chunks(path.name, heading, "\n".join(buf), chunk_chars))
    return docs


def _chunks(source: str, heading: str, body: str, chunk_chars: int) -> list[Doc]:
    """把一节正文切成若干 `Doc`；标题与正文都先过 `sanitize_for_index`，空节丢弃。"""
    body = sanitize_for_index(body).strip()
    heading = sanitize_for_index(heading)
    if not body:
        return []
    if len(body) <= chunk_chars:
        return [Doc(f"{source}#{heading}#0", source, heading, body)]
    out: list[Doc] = []
    for idx, i in enumerate(range(0, len(body), chunk_chars)):
        out.append(Doc(f"{source}#{heading}#{idx}", source, heading, body[i : i + chunk_chars]))
    return out


def load_dir(path: Path) -> list[Doc]:
    """读目录下所有 `.txt` 与 `.md`（各自按名字排序，保证索引顺序稳定）。"""
    return load_docs(sorted(path.glob("*.txt")) + sorted(path.glob("*.md")))
