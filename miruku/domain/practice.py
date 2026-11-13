"""练习目录与配练计划：`rating_practice_catalog` 工具的纯函数实现。

保证：纯代码路径，不含 LLM 改写节点，同一输入恒定输出。也正因为它是纯的，
「再推荐几首」才必须靠 `RecommendationLedger` 记账，而不能指望模型自己回忆上一轮推过什么。
分档与排序规则见 `docs/data.md §4.4`。

不负责：不查库、不取全服达成率（候选由工具层装配成 `Candidate` 传进来）；
不定义单曲 Rating 公式（那是 `rating.py`）；`LEVEL_CAP_SEGMENTS` 与 `LEVEL_TO_RATING`
只是提示词表格的镜像，数字改了要同时改 `prompts/`，否则两边说法会不一致。

推荐条件（两条都要满足）：
① 标称定数 ≥ SSS+ 达标所需 —— 再低连最好评级都到不了目标平均线，推它白练；
② 拟合定数 ≤ 能稳定打的上限 —— 实际难度不能超过上限。

分档依据是全服达成率（水鱼 `chart_stats.avg`）：≥100% 稳分区、99%–100% 主练区、
＜99% 挑战区。定数再高，全服只有 S/S+ 也不算稳区。
档内排序：全服达成率降序 → 拟合 − 标称升序 → 拟合定数 → 曲名。
没有全服数据时（干净检出 / CI）降级为按拟合定数对照「达标所需评级」分档，
排序只看拟合 − 标称，返回的 `basis` 记为 `nominal`。
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

#: 评级 → (评价系数, 该档的"代表达成率")。
#: 代表达成率取该档下界：用它算「达到平均线至少要多少定数」，取下界才是最小可行值，
#: 取档内中间值会低估所需定数，玩家按那个定数打不到目标。
_COEF: dict[str, tuple[float, float]] = {
    "SSS+": (22.4, 1.005),
    "SSS": (21.6, 1.0),
    "SS+": (21.1, 0.995),
    "SS": (20.8, 0.99),
    "S+": (20.3, 0.98),
    "S": (20.0, 0.97),
    "AAA": (16.8, 0.94),
}

#: 练习标签扩展（TS 原样）。作用是放宽检索召回，不是分类：
#: 用户说「交互」时，散打与错位也该被搜出来。
_TAG_MAP: dict[str, tuple[str, ...]] = {
    "交互": ("交互", "散打", "错位"),
    "散打": ("散打", "大位移", "错位"),
    "错位": ("错位", "散打", "反手"),
    "转圈": ("转圈", "扫键"),
    "扫键": ("扫键", "转圈"),
    "一笔画": ("一笔画", "星星谱"),
    "星星": ("星星谱", "一笔画"),
    "底力": ("底力谱", "键盘谱", "散打"),
    "体力": ("体力谱", "高物量"),
    "准度": ("键盘谱", "定拍", "星星谱"),
    "精度": ("键盘谱", "定拍"),
    "爆发": ("爆发", "纵连"),
    "纵连": ("纵连", "爆发"),
    "反手": ("反手", "错位"),
    "跳拍": ("跳拍", "定拍"),
    "绝赞": ("绝赞段"),
    "大位移": ("大位移", "散打"),
    "高物量": ("高物量", "体力谱"),
}

#: prompt L27：当前 Rating → 能稳定打的定数上限。
#: 阈值必须保持升序：`level_cap_for_rating` 不 break，靠最后一个命中的段胜出，
#: 顺序被打乱后结果会随书写顺序变。
LEVEL_CAP_SEGMENTS: tuple[tuple[int, float], ...] = (
    (0, 8.5),
    (7000, 9.5),
    (8000, 10.5),
    (10000, 12.0),
    (12000, 13.5),
    (13500, 14.3),
    (15000, 15.0),
)

#: prompt L84：只给等级时对 Rating 的估算（(下限, 上限, 估算值)）。
#: 这张表当前只作文档用，代码里没人读它；真正的分档在 `rating_estimate_for_level`。
#: 两处表达同一件事，改估算值必须一起改，否则表里的数和实际返回的数是两个版本。
LEVEL_TO_RATING: tuple[tuple[str, int | None, int | None, int], ...] = (
    ("3-6", 3, 6, 4000),
    ("7-9", 7, 9, 6000),
    ("10-11", 10, 11, 8500),
    ("12", 12, 12, 11000),
    ("13", 13, 13, 12500),
    ("14", 14, 14, 14000),
    ("14+", 15, 15, 14500),
)

#: 已废弃：SSS+ 达标所需定数再往下留的余量。
#: 低于 SSS+ 达标线的谱面连最好评级都到不了平均线，推它只会让玩家白练，所以余量一律不收。
#: 常量留着是为了不打断可能还在 import 它的旧调用方，当前仓库内已无引用。
NEED_FLOOR_MARGIN = 0.0


def js_round(x: float) -> int:
    """JS `Math.round`：.5 向 +∞ 取整（Python 的 round 是银行家舍入）。

    只在与 TS 实现对齐的地方用它。单曲 Rating 的取整在 `rating.py` 走 Decimal 的
    `ROUND_FLOOR`，两者不能互换：一个是四舍五入到整数，一个是向下取整。
    """
    return math.floor(x + 0.5)


def r1(x: float) -> float:
    """保留 1 位小数，与 TS 的 `Math.round(x*10)/10` 一致。

    先乘 10 再 `js_round`，不能换成 `round(x, 1)`：Python 的 `round` 在 .5 上向偶数取，
    13.25 会变成 13.2，而 TS 给 13.3。
    """
    return js_round(x * 10) / 10


def ceil1(x: float) -> float:
    """向上取到 1 位小数。

    「达到平均线所需最低定数」必须**向上**取：向下取整会给出一个其实到不了线的定数
    （例：目标 300 时 SSS+ 精确需要 13.326，向下取整成 13.3 只有 299 分 —— 自相矛盾）。
    里面的 `round(x * 10, 9)` 是抹浮点尾巴：13.3 在二进制里可能落成 133.00000000000003，
    直接 ceil 会平白多出 0.1。
    """
    return math.ceil(round(x * 10, 9)) / 10


def level_cap_for_rating(rating: int) -> float:
    """prompt L27 的分段映射。14000 → 14.3（不是 13.5）。

    不 break、取最后一个命中的段：阈值升序保证了「最后命中」就是「不超过它的最大段」。
    """
    cap = LEVEL_CAP_SEGMENTS[0][1]
    for threshold, value in LEVEL_CAP_SEGMENTS:
        if rating >= threshold:
            cap = value
    return cap


def rating_estimate_for_level(level: int | str) -> int | None:
    """prompt L84：只给等级时估算 Rating。接受 6 / "13" / "14+"。

    `+` 的判断在解析整数之前，所以 "14+" 走 14500 而不是 14000。
    15 及以上、以及解析不出整数的输入返回 None —— 不向外推，估一个错的数比不估更糟。
    """
    text = str(level).strip()
    if text.endswith("+"):
        return 14500
    try:
        n = int(text)
    except ValueError:
        return None
    if 3 <= n <= 6:
        return 4000
    if 7 <= n <= 9:
        return 6000
    if 10 <= n <= 11:
        return 8500
    if n == 12:
        return 11000
    if n == 13:
        return 12500
    if n == 14:
        return 14000
    return None


def default_target(rating: int) -> int:
    """prompt L25：只给当前分时默认目标 = 当前 +500（12000 分及以上 +1000）。"""
    return rating + (1000 if rating >= 12000 else 500)


def level_cap_from_level(level: float) -> float:
    """prompt L85：用户说"能打 N 级"时 cap = N + 0.3。

    0.3 是 L85 里写死的半档余量，不是从拟合定数推出来的。改它等于改 L85 的规则，
    两处要一起改。外面的 `r1` 负责把它收成 1 位小数：10 + 0.3 在二进制里不是精确值。
    """
    return r1(float(level) + 0.3)


def _expand_tags(focus: str | None) -> list[str]:
    # 六种分隔符先统一成「、」再切：用户不会按我们预期的写法输，逐种 split 更容易漏。
    parts = [p for p in str(focus or "").replace(",", "、").replace("，", "、").replace(";", "、").replace("；", "、").replace("/", "、").replace(" ", "、").split("、") if p.strip()]
    tokens: list[str] = []
    for p in parts:
        p = p.strip()
        if p in _TAG_MAP:
            tokens.extend(_TAG_MAP[p])
        else:
            tokens.append(p)
    # 去重保序；未指定 focus 时不做默认标签过滤（只有用户明确要求才检索标签）。
    # 上限 3 个：标签只用来放宽召回，堆多了会把检索式拉偏。
    seen: set[str] = set()
    uniq = [t for t in tokens if not (t in seen or seen.add(t))]
    uniq = uniq[:3]
    return uniq


@dataclass(frozen=True)
class Tier:
    """一档练习区。`avg_low`/`avg_high` 是**全服达成率**的阈值（百分数，含下不含上）。

    `None` 表示这一侧不设限：稳分区的上界是开的，挑战区的下界也是开的，
    所以三档合起来覆盖全部取值，不会有候选落不进任何一档。
    """

    name: str
    avg_low: float | None
    avg_high: float | None
    label: str

    def contains_avg(self, avg: float) -> bool:
        """全服达成率是否落在本档。含下界、不含上界，所以 100.0 属于稳分区而非主练区。"""
        if self.avg_low is not None and avg < self.avg_low:
            return False
        return not (self.avg_high is not None and avg >= self.avg_high)


#: 三档：稳区 = 全服普遍 SSS 以上；主练 = 99–100%；挑战 = 只有 S/S+
TIERS: tuple[Tier, ...] = (
    Tier("稳分区", 100.0, None, "全服均 ≥100%，SSS 以上是常态"),
    Tier("主练区", 99.0, 100.0, "全服均 99%–100%，SS+~SS 是常态"),
    Tier("挑战区", None, 99.0, "全服均 ＜99%，多数只到 S/S+"),
)


@dataclass(frozen=True)
class Candidate:
    """一张候选谱面（工具层装配，分档与排序在本模块做，便于纯函数单测）。

    `fit_level` / `fit_count` / `avg_achievement` 为 `None` 表示这份数据缺失，不是 0：
    排序与分档都会退回标称定数，`basis` 记为 `nominal`。把它们折成 0 会让候选凭空排到最前。
    """

    title: str
    type: str
    difficulty: str
    level_text: str
    internal_level: float
    fit_level: float | None = None
    fit_count: int | None = None
    avg_achievement: float | None = None
    servers: str = "-"
    level_source: str = ""

    @property
    def fit_delta(self) -> float | None:
        """拟合 − 标称：负数 = 实际比标的简单（推荐优先项）。

        保留 2 位小数：差值只用于排序，1.3000000000000003 这种尾巴会让同分的两项排成随机顺序。
        拟合数据缺失时返回 None，由各排序键自行决定退到标称定数。
        """
        if self.fit_level is None:
            return None
        return round(self.fit_level - self.internal_level, 2)


def normalize_title(title: str) -> str:
    """曲名归一化：只用于「是不是同一首」的判定（大小写、首尾与连续空白不敏感）。

    用 `casefold` 而不是 `lower`：前者折叠得更彻底（ß 之类），而这里不需要任何语言相关规则。
    折叠结果只做键用，不对外展示。
    """
    return " ".join(str(title or "").split()).casefold()


def classify_tier(candidate: Candidate, need_sssp: float, need_sss: float) -> str:
    """判断候选属于哪一档。

    - 有**全服达成率**就按它分（≥100 → 稳；99–100 → 主练；＜99 → 挑战）；
    - 没有（干净检出）就按**拟合定数**对照「达标所需评级」分：
      ≤ SSS+ 所需定数 → 稳；≤ SSS 所需定数 → 主练；其余 → 挑战。

    降级路径的 `0.05` 容差来自 `docs/data.md §4.4.1`：拟合定数本身有 ±0.05 的精度，
    正好卡在边界上的抖动不该让档位翻面。
    """
    if candidate.avg_achievement is not None:
        for tier in TIERS:
            if tier.contains_avg(candidate.avg_achievement):
                return tier.name
        return TIERS[-1].name
    fit = candidate.fit_level if candidate.fit_level is not None else candidate.internal_level
    if fit <= need_sssp + 0.05:
        return TIERS[0].name
    if fit <= need_sss + 0.05:
        return TIERS[1].name
    return TIERS[2].name


def tier_candidates(
    candidates: Iterable[Candidate],
    tier_name: str,
    need_sssp: float,
    need_sss: float,
) -> list[Candidate]:
    """取出属于某一档的全部候选。

    选档逻辑只在这里实现一次：选曲（`rank_tier`）与「该档还剩几首 / 是否已推完」
    都走它，避免两处逻辑写歪。
    """
    return [c for c in candidates if classify_tier(c, need_sssp, need_sss) == tier_name]


def rank_tier(
    candidates: list[Candidate] | tuple[Candidate, ...],
    tier_name: str,
    need_sssp: float,
    need_sss: float,
    limit: int = 3,
    exclude: Iterable[str] | None = None,
) -> list[tuple[Candidate, str]]:
    """给某一档挑候选，返回 `[(Candidate, basis)]`。

    排序：先按**全服达成率降序**（越容易打出高达成率越前），再按「拟合 − 标称」升序
    （同样好打时，标称高、实际好打的优先），最后按拟合定数、曲名。
    没有全服数据的候选排在有数据的后面（`basis` 记为 `nominal`）——
    两组分开排再拼接，是为了不让缺数据的候选靠 `0.0` 这种默认值混进前排。

    `exclude` 是**归一化后**的曲名集合（`RecommendationLedger` 里已推荐过的曲目）：
    被排除的谱面不参与挑选，于是下一次调用自然拿到下一批。
    批内去重用的是原始 `title`，比归一化名更严格，顺带挡掉同一首的另一个难度。
    `Candidate` 里没有 `song_id`，所以同名不同曲在这一层分不开，只能整首一起排掉 ——
    这是已知限制，不是这里该修的。

    池子为空或全被排除时返回空列表，不报错：调用方据此说「这一档推完了」。
    """
    pool = tier_candidates(candidates, tier_name, need_sssp, need_sss)
    if exclude:
        blocked = set(exclude)
        pool = [c for c in pool if normalize_title(c.title) not in blocked]
    scored = [c for c in pool if c.avg_achievement is not None]
    unscored = [c for c in pool if c.avg_achievement is None]
    scored.sort(
        key=lambda c: (
            -(c.avg_achievement or 0.0),
            c.fit_delta if c.fit_delta is not None else 0.0,
            c.fit_level if c.fit_level is not None else 0.0,
            c.title,
        )
    )
    unscored.sort(
        key=lambda c: (
            c.fit_delta if c.fit_delta is not None else 0.0,
            c.internal_level,
            c.title,
        )
    )
    picked: list[tuple[Candidate, str]] = []
    seen: set[str] = set()
    for c in scored + unscored:
        if c.title in seen:                    # 同一首只出一张
            continue
        seen.add(c.title)
        picked.append((c, "avg" if c.avg_achievement is not None else "nominal"))
        if len(picked) >= limit:
            break
    return picked


@dataclass
class RecommendationLedger:
    """**一个会话**里已经推荐过的曲目账本（多轮「再推荐几首」用）。

    为什么需要它：`practice_catalog` 是纯函数，同样的入参永远返回同一批 top3；
    用户接着问「这些我都达成了，再推荐几首」时，模型带着同样的参数再调一次，
    就会把上一轮的曲目原样再端一遍（2026-12-07 用户反馈）。曲目去重必须由代码记住，
    不能指望模型自己回忆——会话消息还会被按轮次裁剪。

    账本按会话持有（`miruku.service.Session.practice_ledger`），只通过**请求级**
    `ToolContext` 克隆传进工具；共享的基座 `ToolContext` 保持 `None`，否则评测、
    CLI 单轮与不同会话之间会互相影响。

    - `titles` 存归一化曲名（`normalize_title`），只用于命中判断；
    - `batches` 是已经给出过推荐的批次数（用于「本批为第 N 批」措辞）。
    """

    titles: list[str] = field(default_factory=list)
    batches: int = 0
    #: 账本所属的服（cn/jp/intl/usa/all）。切服时账本重开，避免国服推过的曲名挡住日服
    region: str = ""

    def seen(self) -> set[str]:
        return set(self.titles)

    def use_region(self, region: str) -> None:
        """地区变了就重开账本。

        「再推荐几首」的上下文是**这个服**的候选池；国服推过的曲名不该让日服少推，
        否则用户切到日服会看到 `skipped_seen` 莫名很大、甚至直接「推完了」。
        """
        region = (region or "").strip().lower()
        if region and self.region and region != self.region:
            self.reset()
        if region:
            self.region = region

    def remember(self, titles: Iterable[str]) -> None:
        """记下一批已推荐的曲名（同一首只记一次），并让批次 +1。"""
        known = set(self.titles)
        for title in titles:
            key = normalize_title(title)
            if key and key not in known:
                known.add(key)
                self.titles.append(key)
        self.batches += 1

    def reset(self) -> None:
        """清空账本（用户说「重新推荐」或开新会话时）。"""
        self.titles.clear()
        self.batches = 0
        self.region = ""

    def snapshot(self) -> tuple[list[str], int, str]:
        """轮前快照：一轮失败时回滚，避免「没答出来的推荐」被静默吞掉。"""
        return list(self.titles), self.batches, self.region

    def restore(self, snapshot: tuple[list[str], int, str]) -> None:
        self.titles[:] = snapshot[0]
        self.batches = snapshot[1]
        self.region = snapshot[2]

    def __len__(self) -> int:
        return len(self.titles)


@dataclass(frozen=True)
class PracticePlan:
    """一次配练计划的全部派生量。

    `plan_text` 是给用户看的正文，其余字段供工具层按需返回；
    `table` 是「定数 → 预计单曲 Rating」的对照表，与正文里那一段同源。
    """

    current_rating: int
    target_rating: int
    delta: int
    level_cap: float
    feasible: bool
    low: float
    high: float
    mid: float
    tiers: tuple[Tier, ...]
    tags: tuple[str, ...]
    query: str
    plan_text: str
    table: tuple[tuple[float, int], ...]
    need_sssp: float
    need_sss: float

    @property
    def target_line(self) -> int:
        """目标平均单曲 Rating 的整数上界：240.2 → 241。

        必须 ceil：平均线是「至少要达到」的线，向下取整等于允许差一口气。
        """
        return math.ceil(self.target_rating / 50)


def build_practice_plan(
    current_rating: int,
    target_rating: int | None = None,
    level_cap: float | str | None = None,
    focus: str | None = None,
) -> PracticePlan:
    """移植 `rating_practice_catalog` 的代码节点，产出分档、检索式与正文。

    分档规则见本模块 docstring 与 `docs/data.md §4.4`。这里的算式只负责一件事：
    把目标平均线换算成各评级所需的定数，并保证换算出来的定数**真的**能达标（见下面的自校验）。

    Args:
        current_rating: 当前 Rating
        target_rating: 目标 Rating；为空时按 prompt L25 取默认值
        level_cap: 能稳定打的定数上限；可以是字符串（"14"、"14.5级" 都取第一个数字）
        focus: 想练的配置（交互/散打/转圈/…）；为空时不加标签
    """
    cur = int(current_rating or 0)
    tgt = int(target_rating) if target_rating else default_target(cur)

    delta = max(0, tgt - cur)
    cur_avg = cur / 50
    tgt_avg = tgt / 50
    target_line = math.ceil(tgt_avg)

    # 全库定数上限 15.0：超过它的「所需定数」必须标为不可达，不能原样发给玩家。
    # 这是当前快照的实际最高定数；换快照后若有更高定数，这里的判断会把它误标成不可达，要复核。
    MAX_INTERNAL_LEVEL = 15.0
    need: dict[str, float] = {}
    need_text: list[str] = []
    for grade, (coef, assumed) in _COEF.items():
        exact = target_line / (coef * assumed)
        v = ceil1(exact)
        # 自校验：按这个定数必须真的能达标（浮点/取整都可能差一丝，不够就 +0.1 再验）。
        # `+1e-9` 的理由同 tolerance.py 的 EPS：抹掉浮点除法的尾巴，别让 4.9999999 判成 4。
        while (v <= MAX_INTERNAL_LEVEL
               and math.floor(v * coef * assumed + 1e-9) < target_line):
            v = r1(v + 0.1)
        need[grade] = v
        though = f"{grade}≥{v:.1f}" if v <= MAX_INTERNAL_LEVEL else f"{grade}（需 {v:.1f}，超过全库上限）"
        need_text.append(though)

    # cap 解析：只取字符串里第一个数字。用户会写 "14"、"14.5级"、"我觉得能打14+"，
    # 全都按同一套规则捞第一个数；捞不出来就留 NaN，交给下面的兜底分支。
    cap_raw = "" if level_cap is None else str(level_cap).strip()
    cap = float("nan")
    digits = "".join(ch if (ch.isdigit() or ch == ".") else " " for ch in cap_raw).split()
    if digits:
        try:
            cap = float(digits[0])
        except ValueError:
            cap = float("nan")
    cap_note = ""
    if not math.isfinite(cap) or cap <= 0:
        # 兜底：用 SS 系数 20.8 把「当前平均分」近似回定数，再加 0.8 留一点提升空间。
        # 这是粗估，只用于没给上限的场景；给了上限就一定用用户给的。
        cap = r1(min(15, max(1, cur_avg / 20.8 + 0.8)))
        cap_note = "未提供可稳定打的定数上限，按当前 B50 平均水平反推参考上限"
    cap = max(1, min(15, r1(cap)))

    need_sssp = need["SSS+"]
    need_sss = need["SSS"]
    # 达标可行性：连 SSS+ 都需要超过你能稳定打的上限 → 只能"按上限附近训练"
    feasible = need_sssp <= cap + 1e-9

    # low = 标称定数下限（低于它，连 SSS+ 都到不了平均线 → 永远别推）
    # high = 拟合定数上限（实际难度超过它，你打不动）
    if feasible:
        low = r1(max(1.0, need_sssp))
        high = r1(min(MAX_INTERNAL_LEVEL, cap))
    else:
        low = r1(max(1.0, cap - 0.6))
        high = r1(min(MAX_INTERNAL_LEVEL, cap))
    if high < low:
        # 不可行分支里 low 是从 cap 往回退的，理论上不会超过 high；真超过了也要收成一点，
        # 否则下游会拿到一个负宽度区间，对照表是空的，正文却说给了范围。
        high = low
    mid = r1((low + high) / 2)

    tags = _expand_tags(focus)
    tag_text = "、".join(tags)
    tag_prefix = f"{' '.join(tags)} " if tags else ""
    query = f"{tag_prefix}MASTER 定数 {low:.1f} {mid:.1f} {high:.1f}"

    # 15 张是 B50 里「一次能推动的槽位」的经验值；向上取整，避免说出「每张 +0.33 分」
    # 这种玩家做不到的量。
    g = math.ceil(delta / 15) if delta > 0 else 0
    lines: list[str] = []
    lines.append(f"当前 Rating {cur} → 目标 {tgt}，需要提升 {delta}。")
    lines.append(
        f"按 B50 折算：当前平均单曲 Rating {cur_avg:.1f}，目标平均 {tgt_avg:.1f}（平均线 {target_line}）。"
    )
    if g > 0:
        lines.append(
            f"若用 15 张谱分摊，每张需提升约 {g} 分；用 10 张则约 {math.ceil(delta / 10)} 分。"
        )
    else:
        lines.append("目标不高于当前，主要是稳住现有成绩。")
    lines.append(f"各评级达到平均线所需最低定数：{'，'.join(need_text)}。")
    if feasible:
        lines.append(
            f"推荐条件：**标称定数 ≥ {low:.1f}**"
            f"（再低就连 SSS+ 都到不了平均线 {target_line}，推它白练）；"
            f"**拟合定数 ≤ {high:.1f}**（实际难度在你可打上限内；标称可以高于 {high:.1f}，只要拟合没超）。"
        )
    else:
        lines.append(
            f"提示：按当前上限 {cap:.1f} 直接到目标偏难（SSS+ 也需要 {need_sssp:.1f}），"
            f"以下按上限附近训练，优先把稳分区打到 SSS/SSS+，或增加练习张数。"
        )
    if cap_note:
        lines.append(f"提示：{cap_note}（参考上限 {cap:.1f}）。")
    lines.append(
        "分档依据：**全服达成率**（水鱼 chart_stats 的平均达成率）——≥100% 的谱面大家普遍打到 SSS 以上，"
        "归稳分区；99%–100% 归主练区；＜99% 的只有 S/S+ 为主，归挑战区。"
        "定数再高，只要全服只有 S/S+，就不算稳区。"
    )
    if tags:
        lines.append(f"练习重点标签：{tag_text}。")
    else:
        lines.append("未指定练习重点标签：按全服达成率与拟合定数综合排序。")

    table: list[tuple[float, int]] = []
    i = 0
    # 步长 0.1 定数、上限 60 步 = 6.0 定数跨度，够覆盖任何合法的 low..high 区间。
    # 0.001 的容差是给 `r1` 的浮点尾巴留的：high 是 13.3 时，第 33 步可能算成 13.300000001。
    while i <= 60:
        level = r1(low + i * 0.1)
        if level > high + 0.001:
            break
        table.append((level, math.floor(level * 20.3 * 0.98)))
        i += 1
    lines.append(
        "定数→预计单曲 Rating 对照（统一按 98% 达成率 / S+ 系数 20.3 计算）："
        + "；".join(f"{lv:.1f}→{est}" for lv, est in table)
        + "。"
    )

    return PracticePlan(
        current_rating=cur,
        target_rating=tgt,
        delta=delta,
        level_cap=cap,
        feasible=feasible,
        low=low,
        high=high,
        mid=mid,
        tiers=TIERS,
        tags=tuple(tags),
        query=query,
        plan_text="\n".join(lines),
        table=tuple(table),
        need_sssp=need_sssp,
        need_sss=need_sss,
    )
