"""CLI（typer）：bind / status / data / unbind / ask / chat / eval。

保证：失败给一句可执行的指引（`_fail`），不把栈吐给用户；`--json` 输出同样脱敏，
明文 QQ 与 token 任何时候都不打印。
不负责：不做领域计算、不持有会话——`ask` 是单轮，`chat` 自己管消息列表（最近 10 轮）。

数据没就绪时提示怎么建库，而不是抛异常：第一次跑的人只想知道下一步敲什么。
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import sys
from pathlib import Path

import typer

from ..adapters import divingfish_public
from ..agent.loop import OpenAIBackend, ScriptedBackend, run_turn
from ..agent.tools import build_tools
from ..app import AppContext, build_context
from ..config import Settings, get_settings
from ..domain.practice import RecommendationLedger
from ..service import _trim_rounds
from ..store import bindings, repo
from ..store.divingfish import mask_qq
from ..store.divingfish import snapshot_summary as divingfish_snapshot

app = typer.Typer(add_completion=False, help="咪璐库 · 舞萌 DX 谱面与 Rating 助手")
ROOT = Path(__file__).resolve().parent.parent.parent


def _fail(msg: str) -> None:
    """红字打到 stderr 并以 1 退出；CLI 的错误出口只有这一个。"""
    typer.secho(msg, fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


def _settings() -> Settings:
    """读配置；取值不合法时给一句「哪个变量该填多少」，而不是 pydantic 的英文栈。

    `get_settings()` 已经把 `ValidationError` 收成 `RuntimeError`（见 `miruku/config.py`），
    但 CLI 里每一处都直接 `get_settings()` 的话，那句 `RuntimeError` 又会变成富文本栈——
    用户改错一个数字就看到一屏英文，然后不知道错在哪。
    """
    try:
        return get_settings()
    except RuntimeError as exc:
        _fail(str(exc))


def _build_context(settings: Settings | None = None) -> AppContext:
    """装配上下文；前置没就绪时给一句能照着做的指引，而不是把栈吐给用户。

    两种前置失败的下一步不一样，分别给命令，不合并成「初始化失败」：
    - 没有可用数据集（`FileNotFoundError`，`miruku.app.ensure_db` 抛）；
    - 库打不开或结构过旧（`RuntimeError`，`miruku.app` / `store.schema` 抛，原文已带下一步）。

    这里必须兜住：`build_context` 是每个命令的第一句，裸调的话缺一个数据集就会把
    typer 的富文本栈（源码框 + `FileNotFoundError`）直接打给用户，而模块头注释承诺
    「数据没就绪时提示怎么建库，而不是抛异常」。
    """
    try:
        return build_context(settings)
    except FileNotFoundError as exc:
        _fail(f"{exc}\n  下一步：uv run python scripts/bootstrap_data.py --verify")
    except RuntimeError as exc:
        _fail(str(exc))
    except sqlite3.Error as exc:
        _fail(f"数据库读写失败：{exc}\n  检查 MIRUKU_DB_PATH 与磁盘空间；见 docs/troubleshooting.md §1")


@app.command()
def bind(
    qq: str = typer.Option(..., "--qq", help="你的 QQ 号（只允许绑定本人）"),
    token: str = typer.Option("", "--token", help="水鱼 Import-Token；留空则用 .env 里的值"),
    user_key: str = typer.Option("default", "--user-key"),
    sync: bool = typer.Option(False, "--sync", help="绑定后立刻拉一次 b50 验证连通性"),
    mock: bool = typer.Option(False, "--mock"),
) -> None:
    """绑定本人的水鱼账号：库里只落绑定关系与 token 指纹，明文 token 留在 .env。"""
    settings = _settings()
    real_token = token or settings.divingfish_import_token
    if not real_token:
        _fail("缺少 Import-Token：用 --token 或写进 .env 的 MIRUKU_DIVINGFISH_IMPORT_TOKEN")
    ctx = _build_context(settings)
    try:
        record = bindings.bind(
            ctx.conn, user_key=user_key, qq=qq, token=real_token,
            platform="divingfish", note="v1 仅存绑定，不自动查分",
        )
    finally:
        ctx.close()
    typer.secho(f"已绑定 {record.platform} qq={mask_qq(record.qq)} token_fp={record.token_fp}", fg=typer.colors.GREEN)

    if sync:
        try:
            snap = divingfish_public.fetch_b50(qq, mock=mock or settings.mock)
        except Exception as exc:  # noqa: BLE001
            _fail(f"连通性检查失败：{type(exc).__name__}: {exc}")
        ctx = _build_context(settings)
        try:
            bindings.mark_synced(ctx.conn, rating=snap.rating, user_key=user_key)
        finally:
            ctx.close()
        typer.secho(f"同步成功：nickname={snap.nickname} rating={snap.rating} charts={len(snap.charts)}")


@app.command()
def status(
    user_key: str = typer.Option("default", "--user-key"),
    json_out: bool = typer.Option(False, "--json"),
) -> None:
    """查看绑定状态；`--json` 给脚本用，字段与 `GET /status` 对齐（含 `snapshot`）。"""
    settings = _settings()
    ctx = _build_context(settings)
    try:
        record = bindings.get(ctx.conn, user_key)
        songs = ctx.conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
        sheets = ctx.conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0]
        version = ctx.conn.execute("SELECT version FROM versions ORDER BY release_date DESC LIMIT 1").fetchone()[0]
        # 「绑定」与「成绩快照」是两件事：只跑过 df_sync（没走 bind）时绑定为空，
        # 但「我的 B50」照样可用。这里与 `/status` 调同一个摘要函数，两边不会各说一套。
        snapshot = divingfish_snapshot(ctx.conn, settings.divingfish_subject_ref)
    finally:
        ctx.close()

    if json_out:
        typer.echo(json.dumps({
            "bound": bool(record),
            # --json 也不能带明文 QQ，只给掩码
            "binding": (
                {**record.__dict__, "qq": mask_qq(record.qq)} if record else None
            ),
            "snapshot": snapshot,
            "songs": songs, "sheets": sheets, "current_version": version,
            "model": settings.llm_model, "llm_ready": settings.has_llm, "mock": settings.mock,
        }, ensure_ascii=False, indent=2))
        return

    typer.echo(f"模型：{settings.llm_model}（{'已配置' if settings.has_llm else '缺少 API Key'}）")
    typer.echo(f"数据：{songs} 曲 / {sheets} 谱，当前版本 {version}")
    if record:
        typer.echo(f"绑定：{record.platform} qq={mask_qq(record.qq)} fp={record.token_fp} 绑定于 {record.created_at}")
        typer.echo(f"最近同步：{record.last_sync_at or '从未'}，rating={record.last_rating or '-'}")
    else:
        typer.echo("绑定：未绑定（用 `miruku bind --qq <你的QQ>`）")
    if snapshot["available"]:
        typer.echo(
            f"成绩快照：已同步 {snapshot['fetched_at'][:10]}，rating={snapshot['rating']}"
            "（「我的 B50」可用）"
        )
    else:
        typer.echo("成绩快照：未同步（先跑 scripts/df_sync.py me --records，「我的 B50」才可用）")


@app.command()
def data(json_out: bool = typer.Option(False, "--json")) -> None:
    """数据集体检：来源、规模、当前版本、B15 取枠、理论上限、国服曲库与收录冲突。"""
    settings = _settings()
    ctx = _build_context(settings)
    try:
        counts = {
            "songs": ctx.conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0],
            "sheets": ctx.conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0],
            "aliases": ctx.conn.execute("SELECT COUNT(*) FROM aliases").fetchone()[0],
        }
        row = ctx.conn.execute(
            "SELECT version, release_date FROM versions ORDER BY release_date DESC LIMIT 1"
        ).fetchone()
        # CLI 是运维视角，可以看分服诊断；模型侧只给结论与来源（见 tools/rating.py）
        from ..agent.tools import theoretical_max_diagnostics

        maxinfo = theoretical_max_diagnostics(ctx.tool_ctx)
        cn_max = (maxinfo["servers"].get("cn") or {})
        from ..store import db as db_mod

        payload = {
            "data_source": settings.data_source,
            "db": str(settings.db_path),
            "counts": counts,
            "current_version": row["version"],
            "release_date": row["release_date"],
            "b15_policy": {
                "include_previous_versions": ctx.settings.rating_b15_include_previous,
                "cn_current_version": cn_max.get("current_version"),
                "jp_current_version": (maxinfo["servers"].get("jp") or {}).get("current_version"),
            },
            "max_rating_cn": cn_max.get("max_rating"),
            "max_rating_jp": (maxinfo["servers"].get("jp") or {}).get("max_rating"),
            "max_rating_intl": (maxinfo["servers"].get("intl") or {}).get("max_rating"),
            "max_rating_basis": {"cn": cn_max.get("basis"), "jp": (maxinfo["servers"].get("jp") or {}).get("basis")},
            "cn_catalog": ctx.conn.execute("SELECT COUNT(*) FROM cn_songs").fetchone()[0],
            "cn_versions": [{"version": v, "songs": c} for v, c in repo.cn_versions(ctx.conn)],
            "cn_conflicts": db_mod.cn_conflicts(ctx.conn),
        }
    finally:
        ctx.close()

    if json_out:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    typer.echo(f"数据源：{payload['data_source']}  |  {payload['db']}")
    typer.echo(f"规模：{counts['songs']} 曲 / {counts['sheets']} 谱 / {counts['aliases']} 别名")
    typer.echo(f"当前版本：{payload['current_version']}（{payload['release_date']}）")
    policy = payload["b15_policy"]
    prev = int(policy.get("include_previous_versions") or 0)
    window = f"当前版本 + 上 {prev} 个版本" if prev else "只算当前版本"
    typer.echo(
        f"B15 口径：国服 {policy.get('cn_current_version')}（{window}）"
        f" / 数据版本 {policy.get('jp_current_version')}"
    )
    cn_basis = str((payload.get("max_rating_basis") or {}).get("cn") or "")
    cn_label = "水鱼" if ("水鱼" in cn_basis and "未同步" not in cn_basis) else "dxnet 基线·水鱼未同步"
    typer.echo(
        f"理论最高 Rating：国服 {payload['max_rating_cn']}（{cn_label}）/ 日服 {payload['max_rating_jp']}"
        f" / 国际服 {payload['max_rating_intl']}（dxnet）"
    )
    typer.echo(f"国服曲库：{payload['cn_catalog']} 首有 CN 版本（{len(payload['cn_versions'])} 个版本）")
    if payload["cn_conflicts"]:
        names = "、".join(x["title"] for x in payload["cn_conflicts"][:5])
        typer.echo(f"  ! alt 说国服有、官网无 cn 的歌 {len(payload['cn_conflicts'])} 首：{names} …（只报告，不自动改收录）")


@app.command()
def unbind(user_key: str = typer.Option("default", "--user-key")) -> None:
    """解除绑定：立即删掉记录，没有二次确认（CLI 上敲错命令本来就得自己负责）。"""
    ctx = _build_context(_settings())
    try:
        ok = bindings.unbind(ctx.conn, user_key)
    finally:
        ctx.close()
    if not ok:
        _fail("没有找到绑定记录")
    typer.secho("已解除绑定", fg=typer.colors.GREEN)


@app.command()
def ask(
    question: str = typer.Argument(..., help="一句话问题"),
    show_tools: bool = typer.Option(False, "--show-tools", help="打印工具调用轨迹"),
    mock: bool = typer.Option(False, "--mock", help="用脚本化后端，不联网"),
) -> None:
    """单轮问答，带工具调用；`--show-tools` 打印每次调用的名字、参数与耗时。"""
    settings = _settings()
    ctx = _build_context(settings)
    try:
        if mock or settings.mock:
            backend = ScriptedBackend([{"content": "（mock）固定话术：本次没有调用模型，也没有执行任何工具。", "tool_calls": []}])
        elif not settings.has_llm:
            _fail("缺少 MIRUKU_LLM_API_KEY，先写进 .env")
        else:
            backend = OpenAIBackend(
                base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                model=settings.llm_model, temperature=settings.llm_temperature, timeout=settings.llm_timeout,
            )
        messages = [
            {"role": "system", "content": ctx.system_prompt},
            {"role": "user", "content": question},
        ]
        result = run_turn(backend, ctx.tools, messages, max_steps=settings.llm_max_steps)
    finally:
        ctx.close()

    if show_tools:
        for rec in result.tool_calls:
            flag = "ok" if rec.ok else "FAIL"
            typer.secho(f"[{flag}] {rec.name}({rec.arguments}) {rec.duration_ms}ms", fg=typer.colors.BLUE)
    typer.echo(result.final_text)
    if result.stop_reason != "assistant":
        typer.secho(f"（结束原因：{result.stop_reason}）", fg=typer.colors.YELLOW)


@app.command()
def chat(mock: bool = typer.Option(False, "--mock")) -> None:
    """交互式多轮，保留最近 10 轮（与 Web 共用 `_trim_rounds`，按轮裁不按条数）；`/exit` 或 `/quit` 退出。"""
    settings = _settings()
    ctx = _build_context(settings)
    backend = (
        ScriptedBackend([{"content": "（mock）", "tool_calls": []}] * 1000)
        if (mock or settings.mock) else OpenAIBackend(
            base_url=settings.llm_base_url, api_key=settings.llm_api_key, model=settings.llm_model,
            temperature=settings.llm_temperature, timeout=settings.llm_timeout,
        )
    )
    messages = [{"role": "system", "content": ctx.system_prompt}]
    # 交互式多轮：给本次进程一个「已推荐曲目」账本，「再推荐几首」不会重复（与 Web 一致）。
    # 账本只挂在这一次 CLI 调用的克隆上下文上，不写回共享 `tool_ctx`。
    tools = build_tools(dataclasses.replace(ctx.tool_ctx, practice_ledger=RecommendationLedger()))
    typer.secho("咪璐库已启动，输入 /exit 退出。", fg=typer.colors.GREEN)
    try:
        while True:
            try:
                text = typer.prompt("你")
            except (EOFError, KeyboardInterrupt):
                break
            if text.strip() in ("/exit", "/quit"):
                break
            messages.append({"role": "user", "content": text})
            result = run_turn(backend, tools, messages, max_steps=settings.llm_max_steps)
            typer.secho(f"咪璐库：{result.final_text}", fg=typer.colors.CYAN)
            # 只留最近 10 轮，用 `miruku/service.py::_trim_rounds` 同一份实现：
            # 早先这里按「20 条非 system 消息」硬裁，截断点会落在某个工具对中间，
            # 留下孤儿 tool 消息，只能靠上游报错暴露（`docs/architecture.md §2` 要求
            # 裁剪只有一处实现，这里不再是第二处）。
            messages = _trim_rounds(result.messages, limit_rounds=10)
    finally:
        ctx.close()


@app.command("eval")
def eval_cmd(
    run: bool = typer.Option(False, "--run", help="真的跑用例（默认只做清单自检）"),
    replay: bool = typer.Option(False, "--replay", help="用 oracle 原文回放，验证流水线自洽"),
    limit: int = typer.Option(0, "--limit", help="只跑前 N 条"),
    only: str = typer.Option("", "--only", help="只跑指定 id，逗号分隔"),
) -> None:
    """回归评测：默认只做清单自检；`--run` 真跑模型，`--replay` 用 oracle 原文回放验流水线。"""
    from ..eval import runner as eval_runner

    cases = eval_runner.load_cases()
    total = len(cases)
    with_oracle = sum(1 for c in cases if c.oracle_available)
    typer.echo(f"golden 用例 {total} 条，其中含 oracle {with_oracle} 条")
    if not run:
        typer.echo("加 --run 真跑；加 --replay 用 oracle 回放自检。")
        return

    settings = _settings()
    ctx = _build_context(settings)
    try:
        def _backend(for_cases):
            if replay:
                return eval_runner.ReplayBackend(for_cases)
            if not settings.has_llm:
                _fail("缺少 MIRUKU_LLM_API_KEY")
            return OpenAIBackend(
                base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                model=settings.llm_model, temperature=settings.llm_temperature, timeout=settings.llm_timeout,
            )

        selected = [c for c in cases if not only or c.id in {x.strip() for x in only.split(",")}]
        backend = _backend(selected)
        results = eval_runner.run_all(ctx, backend, selected, limit=limit or None)
        path = eval_runner.write_report(results, settings, backend_name=backend.name)
    finally:
        ctx.close()

    stats = eval_runner.summarize(results)
    typer.secho(
        f"通过 {stats['passed']}/{stats['auto']}（{stats['pass_rate']:.1%}），"
        f"数值类 {stats['numeric_passed']}/{stats['numeric_total']}，跳过 {stats['skipped']}",
        fg=typer.colors.GREEN if stats["numeric_pass_rate"] >= 0.999 else typer.colors.YELLOW,
    )
    typer.echo(f"报告：{path}")


def main() -> None:  # pragma: no cover
    app()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(app())
