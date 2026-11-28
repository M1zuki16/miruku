"""CLI（typer）：bind / status / data / unbind / ask / chat / eval。

保证：失败给一句可执行的指引（`_fail`），不把栈吐给用户；`--json` 输出同样脱敏，
明文 QQ 与 token 任何时候都不打印。
不负责：不做领域计算、不持有会话——`ask` 是单轮，`chat` 自己管消息列表（最近 10 轮）。

数据没就绪时提示怎么建库，而不是抛异常：第一次跑的人只想知道下一步敲什么。
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import typer

from ..adapters import divingfish_public
from ..agent.loop import OpenAIBackend, ScriptedBackend, run_turn
from ..agent.tools import build_tools
from ..app import build_context
from ..config import get_settings
from ..domain.practice import RecommendationLedger
from ..store import bindings, repo
from ..store.divingfish import mask_qq

app = typer.Typer(add_completion=False, help="咪璐库 · 舞萌 DX 谱面与 Rating 助手")
ROOT = Path(__file__).resolve().parent.parent.parent


def _fail(msg: str) -> None:
    """红字打到 stderr 并以 1 退出；CLI 的错误出口只有这一个。"""
    typer.secho(msg, fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


@app.command()
def bind(
    qq: str = typer.Option(..., "--qq", help="你的 QQ 号（只允许绑定本人）"),
    token: str = typer.Option("", "--token", help="水鱼 Import-Token；留空则用 .env 里的值"),
    user_key: str = typer.Option("default", "--user-key"),
    sync: bool = typer.Option(False, "--sync", help="绑定后立刻拉一次 b50 验证连通性"),
    mock: bool = typer.Option(False, "--mock"),
) -> None:
    """绑定本人的水鱼账号：库里只落绑定关系与 token 指纹，明文 token 留在 .env。"""
    settings = get_settings()
    real_token = token or settings.divingfish_import_token
    if not real_token:
        _fail("缺少 Import-Token：用 --token 或写进 .env 的 MIRUKU_DIVINGFISH_IMPORT_TOKEN")
    ctx = build_context(settings)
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
        ctx = build_context(settings)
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
    """查看绑定状态；`--json` 给脚本用，字段与 `GET /status` 对齐。"""
    settings = get_settings()
    ctx = build_context(settings)
    try:
        record = bindings.get(ctx.conn, user_key)
        songs = ctx.conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
        sheets = ctx.conn.execute("SELECT COUNT(*) FROM sheets").fetchone()[0]
        version = ctx.conn.execute("SELECT version FROM versions ORDER BY release_date DESC LIMIT 1").fetchone()[0]
    finally:
        ctx.close()

    if json_out:
        typer.echo(json.dumps({
            "bound": bool(record),
            # --json 也不能带明文 QQ，只给掩码
            "binding": (
                {**record.__dict__, "qq": mask_qq(record.qq)} if record else None
            ),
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


@app.command()
def data(json_out: bool = typer.Option(False, "--json")) -> None:
    """数据集体检：来源、规模、当前版本、B15 取枠、理论上限、国服曲库与收录冲突。"""
    settings = get_settings()
    ctx = build_context(settings)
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
    typer.echo(f"B15 口径：{payload['b15_policy']}")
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
    ctx = build_context(get_settings())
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
    settings = get_settings()
    ctx = build_context(settings)
    try:
        if mock or settings.mock:
            backend = ScriptedBackend([{"content": "（mock）已收到问题，工具链路可用。", "tool_calls": []}])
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
    """交互式多轮，保留最近 10 轮（20 条非 system 消息）；`/exit` 或 `/quit` 退出。"""
    settings = get_settings()
    ctx = build_context(settings)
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
            messages = result.messages
            typer.secho(f"咪璐库：{result.final_text}", fg=typer.colors.CYAN)
            # 只留最近 10 轮。CLI 不经过 ChatService，这里按 20 条非 system 消息直接裁，
            # 没有 _trim_rounds 的轮边界对齐：截断点落在某个工具对中间时，
            # 留下的是孤儿 tool 消息，只能靠上游报错暴露。交互式场景下代价可接受。
            non_system = [m for m in messages if m["role"] != "system"]
            if len(non_system) > 20:
                messages = [messages[0], *non_system[-20:]]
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

    settings = get_settings()
    ctx = build_context(settings)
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
