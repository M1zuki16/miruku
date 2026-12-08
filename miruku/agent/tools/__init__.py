"""工具定义：模型能调用的全部能力，以及它们共用的上下文与 helper。

保证：工具是确定性代码——同样的入参得到同样的返回；数值一律经 `miruku/domain/` 的纯函数，
工具自己不实现算术、不加容差（`docs/conventions.md §4.1`）。
不负责：不选工具、不组织语言（那是模型的事），不裁剪上下文（在 `miruku/service.py`）。

返回结构统一为 dict，由 `miruku/agent/loop.py` 序列化成 JSON 交给模型。
子模块分工：`lookup` 查曲与定数、`rating` 算分与写成绩、`practice` 推分目录、
`intel` 视频与情报；共享 helper 与注册表留在本文件。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from ...domain.models import ScoreEntry
from ...domain.practice import RecommendationLedger
from ...kb.bm25 import BM25Index
from ...store import repo


@dataclass
class ToolContext:
    """一次请求的工具上下文：连接、索引、地区、成绩与账本。

    除缓存与账本外都按请求克隆（`ChatService._request_ctx`），所以 `region_server`
    这类请求私有字段不需要锁；`practice_ledger` 是会话级可变对象，克隆时共享同一个实例。
    """

    conn: sqlite3.Connection
    kb: BM25Index | None = None
    #: 第三方百科快照（背景知识，与规则语料分开建索引；见 miruku/kb/wiki.py）
    wiki: BM25Index | None = None
    #: 百科清单：文件名 → 出处/许可（`kb_search(scope="wiki")` 回传 source_url）
    wiki_sources: dict[str, dict[str, Any]] = field(default_factory=dict)
    scores: list[ScoreEntry] = field(default_factory=list)  # 目前仅本人（v1 不查分）
    mock: bool = False  # MOCK=1 时外部适配器返回夹具
    # B15 候选含前几个版本：1 = 当前版本 + 上一版本（默认，与 DXrating 一致）
    b15_include_previous: int = 1
    ap_bonus: bool = True
    region_server: str = "cn"  # 推荐按该服收录过滤：cn/jp/intl/usa/all
    settings: Any = None  # 配置（工具需要索引路径等）；未注入时用 get_settings()
    subject_ref: str = ""  # 水鱼绑定 subject（ref:<sha256>），用于「我的 B50」
    enable_write: bool = False  # 水鱼写成绩开关（对应 MIRUKU_DIVINGFISH_ENABLE_WRITE）
    #: 本会话已推荐过的曲目账本（多轮「再推荐几首」去重）；由接口层按会话注入，
    #: 共享 ctx / 评测 / 单轮 CLI 保持 None = 不做跨轮去重（同一入参恒定输出）。
    practice_ledger: RecommendationLedger | None = None
    _alias_index: Any = field(default=None, repr=False)

    def alias_index(self):
        """缓存别名索引：整库归一化只做一次，之后每次工具调用复用同一份。"""
        if self._alias_index is None:
            from ...domain.alias import AliasIndex

            self._alias_index = AliasIndex(repo.load_alias_entries(self.conn))
        return self._alias_index

    # 外部适配器延迟导入：import 本包时不建连接、不发请求
    def bili_search(self, keyword: str, limit: int = 5):
        from ...adapters import bilibili

        return bilibili.search_videos(keyword, limit=limit, mock=self.mock)

    def intel_search(self, query: str, limit: int = 5) -> dict[str, Any]:
        """情报检索：官方层（B 站官号 + 官方情报站）与第三方层（B 站资讯 UP + 百科快照）。

        两层各自降级、互不兜底；第三方层可用 `MIRUKU_INTEL_THIRD_PARTY=0` 关掉，
        关掉时返回里连第三方源状态都不出现（与「第三方全挂了」区分开）。
        """
        from ...adapters import intel_sources

        third_party = True
        if self.settings is not None:
            third_party = bool(getattr(self.settings, "intel_third_party", True))
        return intel_sources.collect(
            query,
            limit=limit,
            mock=self.mock,
            third_party=third_party,
            wiki_sources=self.wiki_sources,
        )


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., dict[str, Any]]


#: 合法的服务器取值。非法值回落到默认服（cn）：透传给下游 SQL 会让查询静默返回空。
_ALLOWED_SERVERS = ("cn", "jp", "intl", "usa", "all")


def _norm_server(server: str | None, default: str = "cn") -> str:
    srv = str(server or "").strip().lower() or (default or "cn")
    return srv if srv in _ALLOWED_SERVERS else (default or "cn")


def _clamp(value: Any, low: int, high: int, default: int) -> int:
    """整数钳制：`None` 或不可转成 int 时给默认值，越界取边界，不抛错。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(n, high))


#: 检索类入参的字符上限兜底值，真正的上限读 `Settings.max_query_chars`。
#: 必须有个硬上限：4000 字的 keyword 会让 difflib 全表比对跑到 2–4 s，请求直接超时。
MAX_QUERY_CHARS = 200


def _clip(value: Any, limit: int | None = None) -> str:
    """字符串长度钳制：超上限直接截断，不抛错。`limit` 缺省时读配置。"""
    if limit is None:
        from ...config import get_settings

        limit = int(get_settings().max_query_chars or MAX_QUERY_CHARS)
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[:limit]


from .intel import (
    _arcade_lookup,
    _bilibili_search,
    _kb_search,
    _video_query,
    _web_search,
)
from .lookup import (
    ALIAS_DISPLAY_LIMIT,
    _level_lookup,
    _level_sort_key,
    _resolve_alias,
    _search_songs,
    _sheet_dict,
    _sheet_dict_df,
    _sheet_stats,
    _song_detail,
)
from .practice import _practice_catalog, _practice_pool
from .rating import (
    THEORETICAL_MAX_BASIS,
    _b50_summary,
    _calc_single_rating,
    _df_current_label,
    _df_snapshot_date,
    _required_achievement,
    _theoretical_max,
    _theoretical_max_cn,
    _theoretical_max_dxnet,
    _update_score,
    theoretical_max_diagnostics,
    theoretical_max_for_server,
)


def build_tools(ctx: ToolContext) -> dict[str, Tool]:
    """把 16 个工具组装成 `名字 → Tool`；handler 用 `partial` 绑上下文，字典按请求重建。"""
    return {
        t.name: t
        for t in [
            Tool("search_songs", "按曲名/别名/错字模糊查找歌曲，返回候选", {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "用户原话里的关键词，保留原样"},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["keyword"],
            }, partial(_search_songs, ctx)),
            Tool("song_detail", "查询某首歌（可指定难度）的谱面：定数/物量/谱师/收录/版本", {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "difficulty": {"type": "string", "description": "basic/advanced/expert/master/remaster 或 绿/黄/红/紫/白谱"},
                    "server": {"type": "string", "enum": ["cn", "intl", "jp", "usa"], "description": "问的是哪个服的定数；用户说国服/国区=cn（默认），日服=jp，国际服=intl"},
                },
                "required": ["title"],
            }, partial(_song_detail, ctx)),
            Tool("level_lookup", "按定数反查全部谱面（默认排除宴谱）", {
                "type": "object",
                "properties": {
                    "internal_level": {"type": "number"},
                    "include_special": {"type": "boolean", "default": False},
                    "server": {"type": "string", "enum": ["cn", "intl", "jp", "usa"], "description": "按哪个服的定数反查；默认 cn"},
                },
                "required": ["internal_level"],
            }, partial(_level_lookup, ctx)),
            Tool("sheet_stats", "全库统计：某难度（绿/黄/红/紫/白谱）有多少张、按等级分布", {
                "type": "object",
                "properties": {
                    "difficulty": {"type": "string", "description": "basic/advanced/expert/master/remaster 或 紫谱/白谱"},
                    "server": {"type": "string", "enum": ["cn", "intl", "jp", "usa"], "description": "按哪个服的口径统计；默认 cn"},
                },
                "required": [],
            }, partial(_sheet_stats, ctx)),
            Tool("theoretical_max_rating",
                 "当前版本的理论最高 B50（含 AP 加成）：国服按 DXrating 国服定数+国服版本、日服/国际服按 DXrating 计算；禁止心算上限", {
                "type": "object",
                "properties": {
                    "server": {"type": "string", "enum": ["cn", "jp", "intl", "usa"],
                               "description": "问的是哪个服的上限；默认 cn（国服）"},
                },
                "required": [],
            }, partial(_theoretical_max, ctx)),
            Tool("calc_single_rating", "计算单曲 Rating（禁止心算）", {
                "type": "object",
                "properties": {
                    "internal_level": {"type": "number"},
                    "achievement_percent": {"type": "number", "description": "如 100.3 表示 100.3%"},
                    "is_ap": {"type": "boolean", "default": False},
                },
                "required": ["internal_level", "achievement_percent"],
            }, partial(_calc_single_rating, ctx)),
            Tool("required_achievement", "反推：某定数要打到多少达成率才能拿到目标单曲 Rating", {
                "type": "object",
                "properties": {
                    "internal_level": {"type": "number"},
                    "target_rating": {"type": "integer"},
                    "is_ap": {"type": "boolean", "default": False},
                },
                "required": ["internal_level", "target_rating"],
            }, partial(_required_achievement, ctx)),
            Tool("practice_catalog", "按当前/目标 Rating 生成练习目录（确定性三档区间 + 98% 对照）；"
                                    "可打上限由代码按当前分自动算，**不要**传 level_cap。"
                                    "同一会话内再次调用会自动跳过已推过的曲目：用户说「再推荐几首 / 换一批 / "
                                    "这些都会了」时直接再调一次（参数可相同）", {
                "type": "object",
                "properties": {
                    "current_rating": {"type": "integer"},
                    "target_rating": {"type": "integer"},
                    "user_level": {"type": "number",
                                   "description": "仅在用户**明确说**「我能稳定打 N 级」时传 N；工具按 N+0.3 作为可打上限"},
                    "focus": {"type": "string", "description": "交互/散打/转圈/一笔画/底力/体力/准度 等"},
                    "server": {"type": "string", "enum": ["cn", "intl", "jp", "usa"], "description": "按哪个服的定数挑候选；默认 cn"},
                    "exclude_titles": {"type": "array", "items": {"type": "string"},
                                       "description": "用户明确点名不要/已经打过的曲名；会跳过这些曲目（会话内已推过的同样自动跳过）"},
                    "fresh": {"type": "boolean", "default": False,
                              "description": "仅在用户明确说「重新推荐 / 从头来」时传 true：清空本会话已推记录，从第一批重来"},
                },
                "required": ["current_rating"],
            }, partial(_practice_catalog, ctx)),
            Tool("resolve_alias", "把外号/梗名/罗马音解析成标准曲名", {
                "type": "object",
                "properties": {"keyword": {"type": "string"}, "limit": {"type": "integer", "default": 5}},
                "required": ["keyword"],
            }, partial(_resolve_alias, ctx)),
            Tool("video_query", "找视频/谱面确认/手元时先生成 B 站检索关键词（primary/fallback/short/typed/url）", {
                "type": "object",
                "properties": {
                    "song": {"type": "string", "description": "游戏内原文曲名"},
                    "nickname": {"type": "string", "description": "通用短昵称，没有就留空"},
                    "difficulty": {"type": "string"},
                    "kind": {"type": "string", "description": "谱面确认/手元/攻略 等"},
                },
                "required": ["song"],
            }, partial(_video_query, ctx)),
            Tool("bilibili_search", "按关键词真实搜索 B 站视频；失败时返回搜索链接", {
                "type": "object",
                "properties": {"keyword": {"type": "string"}, "limit": {"type": "integer", "default": 5}},
                "required": ["keyword"],
            }, partial(_bilibili_search, ctx)),
            Tool("web_search", "情报搜索：版本/活动/赛事/新曲（官方官号与官网为准，第三方只作补充，不查机厅）", {
                "type": "object",
                "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 5}},
                "required": ["query"],
            }, partial(_web_search, ctx)),
            Tool("arcade_lookup", "机厅查询：哪家店有舞萌/几台/什么版本/币价/地址/营业时间（BEMANICN 街机地图）", {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市或区县名，如 上海 / 北京 / 静安区"},
                    "keyword": {"type": "string", "description": "店名或地址关键词，可留空"},
                    "limit": {"type": "integer", "default": 5},
                    "only_maimai": {"type": "boolean", "default": True, "description": "只要有机台的店"},
                },
                "required": [],
            }, partial(_arcade_lookup, ctx)),
            Tool("kb_search", "检索规则类知识（收录规则/B50 修订/高频问答/别名由来）；"
                              "scope=wiki 时检索第三方百科背景（系列/玩法/术语/版本沿革）", {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "k": {"type": "integer", "default": 5},
                    "scope": {"type": "string", "enum": ["rules", "wiki"], "default": "rules",
                              "description": "rules=规则语料（默认）；wiki=第三方百科背景，只作解释与出处"},
                },
                "required": ["query"],
            }, partial(_kb_search, ctx)),
            Tool("b50_summary", "本人 B50（需已绑定水鱼账号并同步成绩）：B15/B35 明细与总分。"
                               "只用于用户问「我的成绩」；查他人成绩一律拒绝，禁止调用本工具", {
                "type": "object", "properties": {}, "required": [],
            }, partial(_b50_summary, ctx)),
            Tool("update_score", "代用户上传/修改舞萌成绩：默认只预览，用户明确确认后才 confirm=true 写入", {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "曲名（唯一凭证，必须与查分器一致）"},
                    "type": {"type": "string", "enum": ["SD", "DX"]},
                    "level_index": {"type": "integer", "description": "0-4（Basic→Re:Master）"},
                    "achievements": {"type": "number", "description": "达成率，如 100.5"},
                    "fc": {"type": "string", "description": "fc/fcp/ap/app 或空"},
                    "fs": {"type": "string", "description": "sync/fs/fsp/fsd/fsdp 或空"},
                    "confirm": {"type": "boolean", "default": False,
                                "description": "用户明确同意写入后才传 true"},
                },
                "required": ["title", "type", "level_index", "achievements"],
            }, partial(_update_score, ctx)),
        ]
    }


def openai_tools(tools: dict[str, Tool]) -> list[dict[str, Any]]:
    """转成 OpenAI function-calling 的 tools 数组（与 `loop` 里的内联写法同格式）。"""
    return [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
        for t in tools.values()
    ]
