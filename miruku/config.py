"""配置：pydantic-settings + .env（密钥零硬编码）。

保证：所有默认值只在这里定义一次。环境变量统一前缀 `MIRUKU_`，清单见 `.env.example`；
`scripts/check_env_example.py` 会核对示例里出现的键都在 `Settings` 里存在（失效键算失败），
反向不要求穷举。`extra="ignore"` 让多余的环境变量被忽略，不会因为多写一行就起不来。

不负责：不做业务校验 —— `region_server` 写成 `us`、`data_source` 写成 `site2` 都不会在这里
被拦下，取值检查在各消费方（例如 `app._pick_dataset` 对非法值回落 `auto`）；
不读数据文件，也不装配对象，装配在 `miruku/app.py`。
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
#: 包内资源根目录（随 wheel 分发；用 ``__file__`` 定位，安装到 site-packages 后依然正确）
RESOURCES_DIR = Path(__file__).resolve().parent / "resources"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MIRUKU_",
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM（OpenAI 兼容）
    llm_base_url: str = "https://api.deepseek.com"
    llm_api_key: str = ""
    llm_model: str = "deepseek-flash"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    # 上限 20：再多步也不会更准，只是把一次问答拖到几分钟
    llm_max_steps: int = Field(default=6, ge=1, le=20)
    llm_timeout: float = Field(default=60.0, gt=0.0, le=600.0)

    # Rating 规则（版本更新后可能需要调整，代码不用改）
    # B15 新曲枠包含前几个版本：1 = 当前版本 + 上一版本（DXrating 官方说明：CiRCLE 起含上一版本）
    rating_b15_include_previous: int = Field(default=1, ge=0, le=3)
    # AP 是否 +1：日服 CiRCLE 起为 True；国服代次待官方确认，先用开关控制（默认保持现状）
    rating_ap_bonus: bool = True
    # 对外展示的地区/版本标签（与日服数据版本分开）
    region_label: str = "国服 舞萌DX 2026 / CN1.56-F"
    # 推荐/列表按哪个服过滤收录：cn（默认）｜jp｜intl｜usa｜all
    region_server: str = "cn"
    data_snapshot: str = "2026-12-04"

    # 数据
    db_path: Path = ROOT / "data" / "miruku.db"
    dxdata_path: Path = ROOT / "data" / "raw" / "dxdata.json"
    site_path: Path = ROOT / "data" / "raw" / "dxdata_v1_site.json"
    github_path: Path = ROOT / "data" / "raw" / "dxdata_v2_converted.json"
    # 官网 v2 压缩格式原始文件（可经 convert_compact 装载）
    v2_compact_path: Path = ROOT / "data" / "raw" / "dxdata_v2_site.json"
    alt_cn_path: Path = ROOT / "data" / "raw" / "alt_maidata.json"
    # auto = 官网 v1 > 官方 API > GitHub v2 > 官网 v2 压缩；可强制 site / official / github / v2
    data_source: str = "auto"
    patches_path: Path = ROOT / "data" / "patches" / "cn_collection.yaml"
    kb_dir: Path = ROOT / "data" / "kb"
    # 第三方百科快照（萌娘百科 / maimai 中文维基）：只作背景检索，不进 SQLite、不作数值来源。
    # 目录内 SOURCES.json 登记出处/许可/抓取日期/哈希；索引只收清单里的文件。
    wiki_dir: Path = ROOT / "data" / "wiki"
    # 自有别名语料（带 source 列；入库，随仓库提交）
    alias_corpus_path: Path = ROOT / "data" / "aliases" / "aliases.csv"
    # 运行时规则语料（收录判定 / 修订说明 / 别名补充 / 高频问答 / 定数表）。
    # 默认指向包内资源 miruku/resources/kb，与仓库工作目录和外部导出目录无关；
    # 字段名保留是为了兼容既有的 MIRUKU_KB_SOURCE_DIR 环境变量。
    kb_source_dir: Path = RESOURCES_DIR / "kb"
    prompt_dir: Path = ROOT / "prompts"

    # 水鱼（只查本人；OAuth 接入见 miruku/adapters/divingfish_oauth/）
    divingfish_qq: str = ""
    divingfish_import_token: str = ""
    # 绑定后的 subject（ref:<sha256>）；工具层「我的 B50」用它取最新快照
    divingfish_subject_ref: str = ""
    # OAuth（水鱼账号）：client_id 是公开标识，client_secret 是机密凭据（只在 .env / 环境变量）
    divingfish_client_id: str = ""
    divingfish_client_secret: str = ""
    # auto（有 secret 走 confidential，无 secret 走 public）/ confidential / public
    divingfish_client_mode: str = "auto"
    # 应用控制台登记的回调（用户确认：http://127.0.0.1:8000/，端口 8000 与本地 Web UI 相同）
    divingfish_redirect_uri: str = "http://127.0.0.1:8000/"
    # 已批准 scope（maimai 写权限已过审；CHUNITHM 两项仍被授权端拒绝，先不申请）
    # 实际生效 = 本值 ∩ 应用已批准 ∩ 用户已授权
    divingfish_scope: str = (
        "openid profile prober.profile.read prober.records.read prober.records.write"
    )
    # refresh token 落盘位置（data/secrets/ 已 gitignore；不要放进主库）
    divingfish_token_store: Path = ROOT / "data" / "secrets" / "divingfish_token.json"
    # 写/删类端点默认关闭，需要用户显式开启（破坏性操作）
    divingfish_enable_write: bool = False


    # ---- 检索/输入的工程阈值 ----
    # kb_min_score 取 3.0：拿 26 条标注样本（10 条该命中、16 条该不命中）扫过，3.0 起零误命中零漏命中，
    # 再往上到 15 就开始漏，所以落在中间。
    # kb_min_coverage 0.34 落在实测平台区；0.45 起掉召回，暂不改。
    # max_query_chars 200 能覆盖库内最长曲名 149 与最长别名 123，不会被截断；4000 字输入耗时也从 5.4s 降到 0.4s。
    # 样本是自己造的，真实查询分布下这几个值可能还要再调。
    kb_min_score: float = Field(default=3.0, ge=0.0, le=100.0)
    kb_min_coverage: float = Field(default=0.34, ge=0.0, le=1.0)
    # 1..4000：4000 是接口与前端统一的输入上限，检索截断不该超过它
    max_query_chars: int = Field(default=200, ge=1, le=4000)
    # 情报检索是否并入第三方层（B 站非官号资讯 UP、百科快照）。默认开：官方层为准，
    # 第三方只作补充且回答里必须标「第三方，未核实」；关掉即回到「只查官方源」。
    intel_third_party: bool = True
    # 机厅索引（BEMANICN 街机地图，由 scripts/arcade_sync.py 生成；缺失时工具返回 available=false）
    arcade_index_path: Path = Field(default_factory=lambda: ROOT / "data" / "arcade" / "arcades.json")

    # 可选访问口令：非空时，/bind /status /chat /chat/stream 要求 X-API-Token。
    # 为空时：仅允许**本机回环**访问写接口；来自非回环地址且无口令 → 403（见 api/main.py）。
    api_token: str = ""

    # 运行时
    mock: bool = Field(default=False)

    @property
    def has_llm(self) -> bool:
        """有没有配 LLM key。只判空串，不发请求验证 key 是否有效。"""
        return bool(self.llm_api_key)

    @property
    def divingfish_oauth_ready(self) -> bool:
        """OAuth 是否具备最低条件：只有 client_id，是否真能用要等授权流程跑了才知道。"""
        return bool(self.divingfish_client_id)


#: 可调数值的取值范围。pydantic 报的是英文（`Input should be greater than or equal to 1`），
#: 对用户没有帮助，所以这里给一份中文对照：报错时说「应为 1–20」，用户才知道改成多少。
RANGES: dict[str, str] = {
    "MIRUKU_LLM_TEMPERATURE": "0–2",
    "MIRUKU_LLM_MAX_STEPS": "1–20（默认 6）",
    "MIRUKU_LLM_TIMEOUT": "0–600 秒（默认 60）",
    "MIRUKU_RATING_B15_INCLUDE_PREVIOUS": "0–3（默认 1）",
    "MIRUKU_KB_MIN_SCORE": "0–100（默认 3.0）",
    "MIRUKU_KB_MIN_COVERAGE": "0–1（默认 0.34）",
    "MIRUKU_MAX_QUERY_CHARS": "1–4000（默认 200）",
}


def _describe_error(exc: ValidationError) -> str:
    """把 pydantic 的报错压成「哪个变量、该填多少」。"""
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ()))
        env = "MIRUKU_" + loc.upper()
        allowed = RANGES.get(env)
        if allowed:
            parts.append(f"{env} 应为 {allowed}")
        else:
            message = str(err.get("msg", "")).removeprefix("Value error, ")
            parts.append(f"{env}：{message}")
    return "；".join(parts) or "未知字段"


def get_settings() -> Settings:
    """读一次环境与 `.env` 生成配置。

    每次调用都重新读、不做缓存：需要「同一份配置」的调用方自己把返回值存住，
    否则中途改环境变量会出现两个函数看到两份配置。

    取值不合法时抛 `RuntimeError` 而不是 pydantic 的 `ValidationError`：
    后者带一段英文栈和一长串 `For further information visit ...`，用户改错一个数字就撞墙。
    `RuntimeError` 的文案是「哪个环境变量 + 要求什么」，CLI 与 `build_context` 都按它给下一步。
    """
    try:
        return Settings()
    except ValidationError as exc:
        raise RuntimeError(
            "配置有误：" + _describe_error(exc)
            + "\n  取值范围见 .env.example；改完直接重跑，不用重建数据"
        ) from None
