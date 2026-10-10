"""曲名规范化、检索变体与别名匹配。语料来自 `miruku/resources/kb/5-alias_supplement.txt`
与 dxdata 的 `aliases`。

匹配顺序：别名精确 > 别名包含 > 曲名包含。通用词（舞萌、maimai）一律不命中——
它们会污染每一条查询。
"""

from __future__ import annotations

from miruku.domain.alias import best_match, build_query_variants, fold, match, normalize
from miruku.domain.models import AliasEntry

ENTRIES = [
    AliasEntry("s1", "QZKago Requiem", ("白茄子", "茄皇", "垃圾桶安魂曲", "白茄子安魂曲")),
    AliasEntry("s2", "系ぎて", ("つなぎて", "Tsunagite", "玉玉症", "打不到 90 会被赶出去")),
    AliasEntry("s3", "Åntinomiε", ("Åntinomiε",)),
    AliasEntry("s4", "∀", ("倒 A", "全称量词")),
    AliasEntry("s5", "B.B.K.K.B.K.K.", ("bbkk",)),
]


def test_normalize_matches_ts_behaviour() -> None:
    """normalize 必须与前端 TS 版同规则：大小写、括号、装饰符号都折掉。"""
    assert normalize("Halfway(>∀<)") == "halfway"
    assert normalize("M@GICAL☆CURE! LOVE ♥ SHOT!") == "m gical cure love shot"
    assert normalize("  B.B.K.K.B.K.K. ") == "b b k k b k k"
    assert normalize("") == ""


def test_fold_keeps_symbols() -> None:
    """折叠只处理兼容字符：全角字母转半角，符号（∀）原样保留。"""
    assert fold("∀") == "∀"
    assert fold("ＡＢＣ") == "abc"


def test_query_variants_short() -> None:
    """短曲名保留全名，变体依次追加曲名与别名，用于横跨两种叫法检索。"""
    q1, q2 = build_query_variants("白茄子")
    assert q1 == "白茄子 曲名 别名"
    assert q2 == "白茄子 别名"


def test_query_variants_long() -> None:
    """长曲名第一个变体是原串，第二个取尾部片段；整串过长时命中率会掉。"""
    raw = "M@GICAL☆CURE! LOVE ♥ SHOT!"
    q1, q2 = build_query_variants(raw)
    assert q1 == raw
    assert q2 == "gical 别名"


def test_alias_exact_match() -> None:
    """别名精确命中时置信度 ≥ 0.95，reason 标明「别名精确」。"""
    hit = best_match("白茄子", ENTRIES)
    assert hit is not None
    assert hit.title == "QZKago Requiem"
    assert hit.score >= 0.95
    assert "别名精确" in hit.reason


def test_alias_partial_match() -> None:
    """别名包含命中要降级，reason 与精确匹配区分开，不能混成一种说法。"""
    hit = best_match("垃圾桶", ENTRIES)
    assert hit is not None and hit.title == "QZKago Requiem"
    assert "别名包含" in hit.reason


def test_romanized_alias_case_insensitive() -> None:
    """罗马字别名大小写不敏感：tsunagite 与 TsunaGite 是同一个别名。"""
    hit = best_match("tsunagite", ENTRIES)
    assert hit is not None and hit.title == "系ぎて"


def test_unicode_variant_folded() -> None:
    """NFKC 折叠后 Å(U+212B) 与 Å(U+00C5) 同字；原 TS 实现在这里会漏。"""
    hit = best_match("Åntinomiε", ENTRIES)
    assert hit is not None and hit.title == "Åntinomiε"


def test_symbol_title() -> None:
    """纯符号曲名（∀）能命中，不被规范化吃掉。"""
    hit = best_match("∀", ENTRIES)
    assert hit is not None and hit.title == "∀"


def test_unknown_returns_empty() -> None:
    """查不到就返回空，不返回近似项凑数；空串查询返回 None。"""
    assert match("完全不存在的曲子xyz", ENTRIES) == []
    assert best_match("", ENTRIES) is None


def test_limit_and_ordering() -> None:
    """结果数受 limit 约束，并按置信度降序。"""
    found = match("系ぎて", ENTRIES, limit=3)
    assert len(found) <= 3
    assert found[0].title == "系ぎて"

def test_noise_stripping_keeps_title_match() -> None:
    """曲名后跟难度词（系ぎて MASTER）仍命中曲名本身。"""
    entries = [AliasEntry("s1", "系ぎて", ()), AliasEntry("s2", "オールマスター", ("master",))]
    found = match("系ぎて MASTER", entries)
    assert found and found[0].title == "系ぎて"


def test_generic_terms_return_empty() -> None:
    """通用词（舞萌、maimai）不命中任何曲，否则每条查询都能捞出一堆。"""
    entries = [AliasEntry("s1", "OTOGEMA", ("舞萌",)), AliasEntry("s2", "系ぎて", ())]
    assert match("舞萌", entries) == []
    assert match("maimai", entries) == []


def test_cross_script_typo_matches() -> None:
    """跨字符错字（系giて）仍命中，reason 标明「跨字符」。"""
    entries = [AliasEntry("s1", "系ぎて", ()), AliasEntry("s2", "千本桜", ())]
    found = match("系giて", entries)
    assert found and found[0].title == "系ぎて"
    assert "跨字符" in found[0].reason

def test_short_latin_title_does_not_steal_prefix_query() -> None:
    """短拉丁标题（GO!!!）不做包含加权，避免截胡更长的前缀查询。"""
    entries = [AliasEntry("g", "GO!!!", ()), AliasEntry("q", "QZKago Requiem", ("qzkago",))]
    found = match("QZKago", entries)
    assert found and found[0].title == "QZKago Requiem"

def test_alias_index_fastpath_equals_function() -> None:
    """AliasIndex 的快路径与缓存不能改变语义：结果必须与一次性 match() 逐条相同。"""
    from miruku.domain.alias import AliasIndex

    entries = [
        AliasEntry("s1", "系ぎて", ("tsunagite", "玉玉症")),
        AliasEntry("s2", "QZKago Requiem", ("白茄子", "茄皇")),
        AliasEntry("s3", "go!!!", ()),
    ]
    idx = AliasIndex(entries)
    for q in ("系ぎて", "tsunagite", "白茄子", "qzkago", "系giて", "舞萌", "不存在xyz"):
        assert idx.match(q) == match(q, entries), q


def test_alias_index_caches_results() -> None:
    """重复查询走缓存且结果不变；缓存必须真的被填上，否则快路径形同虚设。"""
    from miruku.domain.alias import AliasIndex

    idx = AliasIndex([AliasEntry("s1", "系ぎて", ())])
    first = idx.match("系ぎて")
    second = idx.match("系ぎて")
    assert first == second and idx._cache
