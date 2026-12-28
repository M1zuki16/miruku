"""应用装配：配置 → 数据库 → 知识库 → 工具 → prompt。

保证：CLI 与 FastAPI 都走 `build_context`，两端拿到的是同一套对象，行为不会分叉。
`ensure_db` 按「库里有没有曲目」分流：有就只补 CN 版本目录与快照主体，没有才装载数据集；
两条路都幂等，重复启动不会让数据翻倍或错位。

不负责：不解析命令行、不注册路由（在 `miruku/cli/`、`miruku/api/`）；
不写 prompt 文本（`prompts/`），也不实现工具（`miruku/agent/tools/`）。
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .agent.prompts import RuntimeFacts, build_system_prompt, load_layers
from .agent.tools import Tool, ToolContext, build_tools
from .config import Settings, get_settings
from .kb.bm25 import BM25Index, load_docs
from .kb.wiki import index_files as wiki_index_files
from .kb.wiki import source_meta as wiki_source_meta
from .store import db, repo

#: 只给「规则类」文档做 BM25；主库（1）与特殊曲名（4）不走检索 ——
#: 那两份是数据表和曲名表，进了语料会把每条提问都拉出一堆表行，稀释规则命中的权重。
KB_RULE_FILES = ("2-收录与下架判定规则.md", "3-修订说明v2.0.md", "5-alias_supplement.txt",
                 "6-high_freq_qa.txt", "7-定数14.6-15.0全表.txt")


@dataclass
class AppContext:
    """一次装配的结果。

    `close()` 只关数据库连接；KB / 百科索引是纯内存对象，不必显式释放。
    """

    settings: Settings
    conn: sqlite3.Connection
    kb: BM25Index
    tools: dict[str, Tool]
    system_prompt: str
    #: 第三方百科快照索引（背景知识；缺省 None 兼容历史脚本/测试）
    wiki: BM25Index | None = None
    tool_ctx: ToolContext | None = None

    def close(self) -> None:
        self.conn.close()


def _valid_dataset(path: Path) -> bool:
    """半截/损坏的 JSON 不能当数据用（曾出现过 118KB 截断文件）。

    只认两件事：能解析成 dict，且 `songs` 非空。空 `songs` 和解析失败同权 ——
    截断文件最常见的形态就是语法还合法、内容只剩开头。
    """
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        return isinstance(data, dict) and bool(data.get("songs"))
    except (OSError, ValueError):
        return False


def _pick_dataset(settings: Settings) -> Path | None:
    """按 `data_source` 选数据集。

    优先级（auto）：官方 v1 快照 > 旧官方 API 快照 > GitHub v2 > 官网 v2 压缩。
    GitHub v2 导出可能滞后（当前版本谱面池偏小），所以只在显式指定时优先。

    每个来源带一个字节数门槛，用来挡掉「文件在但是半截」；门槛只是量级判断，
    真正的内容校验在 `_valid_dataset`。显式指定来源时只留那一个候选，找不到返回 None，
    由调用方报错 —— 这里不偷偷回落到别的源，否则用户以为用的是 A，实际读的是 B。
    """
    source = (settings.data_source or "auto").lower()
    if source not in {"auto", "site", "official", "github", "v2"}:
        source = "auto"  # 非法值（含历史遗留）回落 auto，不因拼错就没有数据源
    candidates: list[tuple[str, Path, int]] = [
        ("site", settings.site_path, 3_000_000),        # 官网 /api/v1/dxdata（最新，含别名/收录）
        ("official", settings.dxdata_path, 4_000_000),
        ("github", settings.github_path, 1_000_000),
        ("v2", settings.v2_compact_path, 1_000_000),    # 官网 v2 压缩格式（装载时补默认值）
    ]
    if source != "auto":
        candidates = [c for c in candidates if c[0] == source]
    for _, path, minimum in candidates:
        if path.exists() and path.stat().st_size >= minimum and _valid_dataset(path):
            return path
    return None


def ensure_wiki(conn: sqlite3.Connection, settings: Settings) -> int:
    """百科是主库的常驻部分，建库时一并灌入。

    表为空且 `data/wiki/SOURCES.json` 存在时自动灌入，因此"建库"本身就包含百科；
    wheel 安装没有快照目录，这里静默跳过，表保持空（系统仍可用）。
    幂等：已有 wiki_article 行就直接返回 0。

    灌入失败只打一行 warning 并返回 0，是有意的降级：百科是背景信息，
    坏掉不该挡住查谱。这条按 `docs/conventions.md §6.3` 的要求写明理由。
    """
    wiki_dir = Path(settings.wiki_dir)
    if not (wiki_dir / "SOURCES.json").is_file():
        return 0
    try:
        if conn.execute("SELECT COUNT(*) FROM wiki_article").fetchone()[0]:
            return 0
        from .wiki.ingest import ingest

        return sum(ingest(conn, wiki_dir).values())
    except (OSError, ValueError, sqlite3.Error) as exc:  # 百科坏掉不该挡住查谱
        print(f"warning: 百科自动入库失败（{exc.__class__.__name__}: {exc}），wiki_* 保持空闲状态")
        return 0


def ensure_db(conn: sqlite3.Connection, settings: Settings) -> None:
    """空库时自动装载数据集（见 `_pick_dataset`）+ 补丁层 + 百科。

    顺序有依赖，不能换：主表要先生成（别名、国服目录都靠曲名对齐），
    派生表要跟着同一份 data 算（否则物量与定数会来自两个快照），
    补丁要在装载之后打（它改的是已入库的 `server_ids`）。
    """
    db.init_schema(conn)
    # 水鱼 df_* 表也在这里建（工具层 b50_summary 会读；无绑定/无快照时自动降级）
    from .store import divingfish as df_store

    df_store.init_schema(conn)
    # 百科：主库常驻内容，空则自动灌入
    ensure_wiki(conn, settings)
    if repo.song_count(conn) > 0:
        # 老库也要补 CN 版本目录（幂等）
        db.load_cn_catalog(conn, settings.alt_cn_path)
        # 单 owner 且配了 subject 时，把「未标注」的旧快照回填成本人主体，
        # 否则一旦库里出现第二个账号，机主自己的 B50 会变成 available=false。
        if settings.divingfish_subject_ref:
            df_store.backfill_snapshot_subject(conn, settings.divingfish_subject_ref)
        return
    path = _pick_dataset(settings)
    if path is None:
        raise FileNotFoundError(
            "没有可用数据集：先跑 scripts/bootstrap_data.py（从包内种子恢复，不联网）；"
            "需要在线抓取用 scripts/fetch_data.py"
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if path == settings.v2_compact_path:
        # 官网 v2 压缩格式：补 version/serverIds/isSpecial 默认值后再装载
        from .store import dxdata_v2

        data = dxdata_v2.convert_compact(data)
    db.load_dataset(conn, data)
    # 谱面详情派生表（物量分解 / 分数线 / 定数历史 / 分服覆盖）：空库首次装载时一并回填
    db.load_sheet_details(conn, data)
    patches = db.load_patch_file(settings.patches_path)
    db.apply_cn_patches(conn, patches)
    # 补主库别名表里没有的社区外号（包内规则语料 5-alias_supplement 的事实条目）
    db.load_alias_supplement(conn, settings.kb_source_dir / "5-alias_supplement.txt")
    # 自有别名语料：带 source 列的完整并集（data/aliases/aliases.csv），随仓库提交。
    db.load_alias_corpus(conn, settings.alias_corpus_path)
    # 国服曲库（CrazyKidCN）：补 CN 版本维度（舞萌DX 2021/2022/…）
    db.load_cn_catalog(conn, settings.alt_cn_path)


def load_kb_index(settings: Settings) -> BM25Index:
    """规则语料索引。

    包内资源（`miruku/resources/kb/`，随 wheel 分发）先加载，仓库内 `data/kb/*.md`
    按文件名排序追加在后；排序是为了让同一份语料每次构建出同样的索引。
    文件缺失就跳过，不报错 —— 少一份语料是召回变差，不是启动失败。
    """
    docs = []
    for name in KB_RULE_FILES:
        p = settings.kb_source_dir / name
        if p.exists():
            docs.extend(load_docs([p]))
    # 仓库内人工核对的别名来源（data/kb/*.md），优先级同规则语料
    extra_dir = settings.kb_dir
    if extra_dir.exists():
        docs.extend(load_docs(sorted(extra_dir.glob("*.md"))))
    return BM25Index(
        docs,
        min_score=settings.kb_min_score,
        min_coverage=settings.kb_min_coverage,
    )


def load_wiki_index(settings: Settings) -> BM25Index:
    """第三方百科快照（`data/wiki/SOURCES.json` 登记的文件）单独建索引。

    与规则语料**分开**：百科是背景知识，默认不抢规则文档的命中；只有显式
    `kb_search(scope="wiki")` 才查这个索引。
    """
    docs = load_docs(wiki_index_files(settings.wiki_dir))
    return BM25Index(
        docs,
        min_score=settings.kb_min_score,
        min_coverage=settings.kb_min_coverage,
    )


def build_system(settings: Settings, conn: sqlite3.Connection) -> str:
    """把运行时事实填进 prompt 模板，得到 system prompt。

    当前版本、曲目数、谱面数都从库里现算，不写死在 prompt 里 ——
    写死的那一刻，换快照就会得到一个自称「1,817 曲」而实际不是的系统提示。
    """
    layers = load_layers(settings.prompt_dir)
    facts = RuntimeFacts(
        current_version=repo.current_version(conn),
        song_count=repo.song_count(conn),
        sheet_count=conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0],
        data_snapshot=settings.data_snapshot,
        region_label=settings.region_label,
        ap_bonus=settings.rating_ap_bonus,
        b15_include_previous=settings.rating_b15_include_previous,
    )
    return build_system_prompt(layers, facts)


def _connect(settings: Settings) -> sqlite3.Connection:
    """开库；打不开时给一句能照着做的报错。

    `sqlite3.OperationalError` 的原文只有 `unable to open database file`，最常来自两种操作失误：
    `MIRUKU_DB_PATH` 指到了一个目录，或所在目录没写权限。原文照抛的话，用户看到的是一句
    英文加一段栈，不知道是自己配错了路径。这里统一包成 `RuntimeError`（CLI 与接口都按它分支）。
    """
    try:
        return db.connect(settings.db_path)
    except sqlite3.Error as exc:
        raise RuntimeError(
            f"数据库打不开（{settings.db_path}）：{exc}。"
            "检查 MIRUKU_DB_PATH 是否指向一个可写的文件路径（不是目录）；"
            "不确定就删掉该文件，下次启动会从 data/seed 重建。见 docs/troubleshooting.md §1"
        ) from None


def build_context(settings: Settings | None = None) -> AppContext:
    """装配入口：开连接、建/补库、建两个索引、生成 tools 与 prompt。

    每次调用都新开一条连接，`close()` 由调用方负责。`settings` 不传就现读一份，
    所以测试可以传入临时配置而不改环境变量。
    """
    settings = settings or get_settings()
    conn = _connect(settings)
    ensure_db(conn, settings)
    kb = load_kb_index(settings)
    wiki = load_wiki_index(settings)
    tools_ctx = ToolContext(
        conn=conn,
        kb=kb,
        wiki=wiki,
        wiki_sources=wiki_source_meta(settings.wiki_dir),
        mock=settings.mock,
        b15_include_previous=settings.rating_b15_include_previous,
        ap_bonus=settings.rating_ap_bonus,
        region_server=settings.region_server,
        subject_ref=settings.divingfish_subject_ref,
        enable_write=settings.divingfish_enable_write,
        settings=settings,
    )
    tools = build_tools(tools_ctx)
    return AppContext(
        settings=settings,
        conn=conn,
        kb=kb,
        wiki=wiki,
        tools=tools,
        system_prompt=build_system(settings, conn),
        tool_ctx=tools_ctx,
    )
