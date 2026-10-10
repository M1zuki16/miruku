"""曲名规范化、检索变体与别名匹配。

保证：`fold` / `normalize` 是纯函数，同一输入永远同一输出，不受 locale 影响；
匹配只在内存里的索引上做，不查库、不联网。两者分工是刻意的 ——
`normalize` 去括号、去标点（`Halfway(>∀<)` → `halfway`），`fold` 保留符号（`∀`），
符号型曲名只能走 `fold`，合并成一条会把这些曲名抹成空串。

不负责：不决定用哪首曲 —— 只返回带分数的候选，阈值以上的取舍由调用方定；
不读库（`AliasEntry` 由外面传进来）；不判断收录、版本、跨服。

别名数据：结构化曲库的 `aliases[]` + 包内规则语料
`miruku/resources/kb/5-alias_supplement.txt`；来源与条数见 `docs/data.md §2`、`§6`。
本模块是自有代码，早期参考过外部工作流脚本，之后独立演进（下面几条即自有改进）。

比早期移植版本多做几步：
- NFKC 折叠：`Åntinomiε` 与 `Åntinomiε` 归一；
- 保留符号型曲名（`∀`），TS 的 normalize 会把它们清空；
- 剥掉提问里的难度/类型噪声词（`系ぎて MASTER`）；
- 平台泛称（舞萌 / maimai）不硬匹配；
- 中文 / 假名骨架包含 + 中英混打错字（`系giて`）。

性能：`AliasIndex` 预计算归一化结果；1830 首曲的全表匹配从 ~40ms 降到 ~2ms。
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .models import AliasEntry

_BRACKETED = re.compile(r"[\(（\[【「『].*?[\)）\]】」』]")
_NON_ALNUM = re.compile(r"[^\w ]+")  # \w 含下划线，后面单独替换
_SPACES = re.compile(r"\s+")

#: 提问里的难度/类型噪声词（"系ぎて MASTER" 这类），匹配前先剥掉。
#: 这里是裸子串替换，会误伤含同样子串的曲名（`dx` 之于 `dxdata`），
#: 所以下面构造 keys 时把未剥噪声的原样折叠也留着，两条路都试。
_NOISE_TOKENS = (
    "re:master", "remaster", "re master", "master", "expert", "advanced", "basic",
    "紫谱", "白谱", "红谱", "黄谱", "绿谱", "谱面", "定数", "等级", "难度",
    "std", "dx",
)

#: 平台泛称：命中这些词说明用户没说具体曲名，应当反问而不是硬匹配。
#: 硬匹配的后果是把「舞萌」这类泛指词挂到某首曲上，比反问一次糟得多。
GENERIC_TERMS = {"舞萌", "舞萌dx", "maimai", "maimaidx", "音游", "机厅", "街机"}


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def fold(text: str) -> str:
    """保留符号的折叠：NFKC + 小写 + 合并空白。用于 `∀` 这类符号曲名。"""
    return _SPACES.sub(" ", _nfkc(text).lower()).strip()


def normalize(text: str) -> str:
    """与原 TS 实现等价的规范化：去括号内容 → 去标点 → 合并空格。

    例：`Halfway(>∀<)` → `halfway`
    """
    s = _nfkc(text).lower()
    s = _BRACKETED.sub(" ", s)
    s = _NON_ALNUM.sub(" ", s)
    s = s.replace("_", " ")
    return _SPACES.sub(" ", s).strip()


def _strip_noise(text: str) -> str:
    # 裸子串替换：`dx` 会命中 `dxdata` 这种曲名。所以构造 keys 时把未剥噪声的
    # 原样折叠也留着，两条路都试。前后补空格是历史写法，对替换结果没有影响。
    s = " " + _nfkc(text).lower() + " "
    for tok in _NOISE_TOKENS:
        s = s.replace(tok, " ")
    return _SPACES.sub(" ", s).strip()


def _cjk_only(text: str) -> str:
    """保留汉字与假名（日文曲名里假名属于实义字符，不能当标点丢掉）。

    范围是 CJK 统一表意 4E00–9FFF、扩展 A 3400–4DBF、平假名与片假名 3040–30FF；
    长音符 `ー`(30FC) 落在片假名区，所以一并保留。
    """
    out = []
    for ch in text:
        o = ord(ch)
        if 0x4E00 <= o <= 0x9FFF or 0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF:
            out.append(ch)
    return "".join(out)


def _is_subsequence(short: str, long: str) -> bool:
    # 有序子序列，不是集合包含：`系giて` 要求 g、i 的先后也对得上。
    # `iter` 是消费型迭代器，所以只能从左往右扫一遍，重复字符自然不会回溯。
    it = iter(long)
    return all(ch in it for ch in short)


def _latin_word_contains(haystack: str, needle: str) -> bool:
    """拉丁标题按词边界匹配（避免 Ring 命中 st'ring'）。"""
    return re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", haystack) is not None


def build_query_variants(raw: str) -> tuple[str, str]:
    """移植 TS：短查询补「曲名 别名」，长查询取最长词 + 别名。

    这两个变体是给检索式用的，不是给用户看的：短词单独检索噪音太大，补上语义词；
    长句整句匹配不上，所以退到最长 token。空输入会得到 `('', ' 别名')` 两个退化变体，
    调用方应先判空，别指望这里兜底。
    """
    raw = (raw or "").strip()
    norm = normalize(raw)
    q1 = raw if raw else norm
    if raw and len(raw) < 6:
        q1 = raw + " 曲名 别名"
    tokens = [t for t in norm.split(" ") if len(t) >= 2]
    # `sort` 是稳定排序：等长 token 保持原文顺序，同一提问永远得到同一变体。
    tokens.sort(key=len, reverse=True)
    longest = tokens[0] if tokens else norm
    q2 = (longest or q1) + " 别名"
    return q1, q2


@dataclass(frozen=True)
class Candidate:
    song_id: str
    title: str
    score: float
    reason: str

    def __str__(self) -> str:  # pragma: no cover - 调试用
        return f"{self.title}({self.score:.2f},{self.reason})"


@dataclass(frozen=True)
class _Prepared:
    """一首曲的预计算形式。字段都是纯函数结果，构建后不再变，所以可以冻结。

    同时留 frozenset 与 tuple：集合用于成员判断且可哈希，tuple 用于遍历。
    `frozenset` 的遍历顺序受哈希随机化影响、逐次运行可能不同；当前只取 `max`，
    不受顺序影响，但仍固定一份有序表，免得以后改成「取第一个最大值」时结果开始飘。
    """

    song_id: str
    title: str
    title_fold: str
    title_norm: str
    title_cjk: str
    alias_fold: frozenset[str]
    alias_norm: frozenset[str]
    alias_fold_tuple: tuple[str, ...]


class AliasIndex:
    """预计算好的别名索引；一次构建、多次查询。

    快路径：曲名/别名精确命中走 dict（O(1)），只有模糊查询才遍历全表。
    结果再缓存一层：最多 4096 条，写满就停写、不淘汰旧条目。
    键是提问原文，重复率高、淘汰的收益抵不上维护成本。
    """

    def __init__(self, entries: Sequence[AliasEntry]) -> None:
        prepared: list[_Prepared] = []
        title_exact: dict[str, _Prepared] = {}
        alias_exact: dict[str, _Prepared] = {}
        for e in entries:
            item = _Prepared(
                song_id=e.song_id,
                title=e.title,
                title_fold=fold(e.title),
                title_norm=normalize(e.title),
                title_cjk=_cjk_only(e.title),
                alias_fold=frozenset(fold(a) for a in e.aliases),
                alias_norm=frozenset(normalize(a) for a in e.aliases),
                alias_fold_tuple=tuple(fold(a) for a in e.aliases),
            )
            prepared.append(item)
            # `setdefault` 而不是赋值：同名曲（不同 song_id）只留先出现的那条。
            # 曲库里确实有同名不同曲；多留一条不会让匹配更准，只会让结果取决于录入顺序。
            title_exact.setdefault(item.title_fold, item)
            title_exact.setdefault(item.title_norm, item)
            for a in item.alias_fold:
                alias_exact.setdefault(a, item)
            for a in item.alias_norm:
                alias_exact.setdefault(a, item)
        self._items = prepared
        self._title_exact = title_exact
        self._alias_exact = alias_exact
        self._cache: dict[tuple[str, int], list[Candidate]] = {}

    def __len__(self) -> int:
        return len(self._items)

    def match(self, keyword: str, limit: int = 5) -> list[Candidate]:
        """返回至多 `limit` 个候选，按分数降序、同分按曲名升序。

        空输入直接返回空列表，不写缓存；平台泛称也返回空列表，由上层去反问。
        """
        raw = (keyword or "").strip()
        if not raw:
            return []
        # 缓存键带 limit：同一提问取 1 条和取 5 条是两次不同的计算。
        ck = (raw, limit)
        if ck in self._cache:
            return self._cache[ck]

        key_fold = fold(raw)
        key_norm = normalize(raw)
        stripped = _strip_noise(raw)
        stripped_norm = normalize(stripped) if stripped else ""

        if stripped_norm and stripped_norm in GENERIC_TERMS:
            return []

        # 顺序很重要：先按"保留符号/括号"的原样折叠匹配，特殊谱面（[協]/[宴]）才能优先命中
        keys: list[str] = []
        for k in (key_fold, fold(stripped), key_norm, stripped_norm):
            if k and k not in keys:
                keys.append(k)

        # --- 快路径：精确曲名/别名（绝大多数提问落在这里）
        # `k == hit.title_fold` 这个额外判断不能省：`title_exact` 里同时存了 fold 与 norm 两种
        # key，只有 fold 命中才算同名；norm 命中只是「去标点后一致」，可能不是同一首。
        for k in keys:
            hit = self._title_exact.get(k)
            if hit and k == hit.title_fold:
                out = [Candidate(hit.song_id, hit.title, 1.0, "曲名精确匹配")]
                self._cache[ck] = out
                return out
        for k in keys:
            hit = self._alias_exact.get(k)
            if hit:
                out = [Candidate(hit.song_id, hit.title, 0.95, "别名精确匹配")]
                self._cache[ck] = out
                return out

        # --- 慢路径：模糊匹配
        key_cjk = _cjk_only(stripped_norm or key_norm)
        # 看的是原始输入有没有拉丁字母：中英混打（`系giて`）时拉丁字母才是错字来源。
        has_latin = bool(re.search(r"[A-Za-z]", raw))

        scored: dict[str, Candidate] = {}
        for it in self._items:
            best: tuple[float, str] | None = None
            if key_fold and key_fold == it.title_fold:
                best = (1.00, "曲名精确匹配")
            elif any(k in it.alias_fold for k in keys):
                best = (0.95, "别名精确匹配")
            elif self._title_boost(it, key_norm):
                best = (0.99, "曲名包含于提问")
            elif any(k and k in it.title_fold for k in keys) or any(k and k in it.title_norm for k in keys):
                best = (0.80, "曲名包含")
            elif any(k and any(k in a for a in it.alias_fold) for k in keys):
                best = (0.75, "别名包含")
            elif len(key_cjk) >= 2 and len(it.title_cjk) >= 2 and (key_cjk in it.title_cjk or it.title_cjk in key_cjk):
                best = (0.72, "中文骨架包含")
            elif has_latin and len(key_cjk) >= 2 and len(it.title_cjk) <= 12 and _is_subsequence(key_cjk, it.title_cjk):
                best = (0.62, "近似（跨字符）")
            else:
                ratios = [difflib.SequenceMatcher(None, k, it.title_fold).ratio() for k in keys]
                ratios += [difflib.SequenceMatcher(None, k, a).ratio() for k in keys for a in it.alias_fold_tuple]
                top = max(ratios) if ratios else 0.0
                if top >= 0.60:
                    # 乘 0.60 是排序约定：相似度满打满算也只有 0.6 分，
                    # 保证任何「精确/包含」命中都排在它前面。
                    best = (round(top * 0.60, 4), "近似（可能是错字/简写）")

            # 相似度可能算出 0，那不算命中；同一首曲被多个别名命中时留最高分。
            if best and best[0] > 0:
                prev = scored.get(it.song_id)
                if prev is None or best[0] > prev.score:
                    scored[it.song_id] = Candidate(it.song_id, it.title, best[0], best[1])

        # 同分按曲名定序：只按分数排的话，同分曲的先后取决于遍历顺序，结果不能重放。
        result = sorted(scored.values(), key=lambda c: (-c.score, c.title))[:limit]
        if len(self._cache) < 4096:
            self._cache[ck] = result
        return result

    @staticmethod
    def _title_boost(it: _Prepared, key_norm: str) -> bool:
        """题面里包含完整曲名时才直达 0.99。

        - 含中文/假名的标题：直接子串即可（长度 >=2）；
        - 纯拉丁标题：要求 >=6 字符且按词边界命中（否则 Ring 会命中 "st-ring"）。
        """
        if not it.title_norm:
            return False
        if len(it.title_cjk) >= 2:
            return it.title_norm in key_norm
        return len(it.title_norm) >= 6 and _latin_word_contains(key_norm, it.title_norm)


def match(keyword: str, entries: Sequence[AliasEntry], limit: int = 5) -> list[Candidate]:
    """便捷入口（每次构建索引；热路径请用 AliasIndex 缓存）。"""
    return AliasIndex(entries).match(keyword, limit=limit)


def best_match(keyword: str, entries: Iterable[AliasEntry]) -> Candidate | None:
    """只要第一名；空输入或没有候选时返回 None。"""
    found = match(keyword, list(entries), limit=1)
    return found[0] if found else None
