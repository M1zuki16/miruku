"""前端静态检查：只读 `index.html` 文本，没有浏览器也能拦住回归。

钉的是页面上必须出现什么：Mock 徽标、版本来源、错误分类文案、重试与会话重置的行为。
"""

from __future__ import annotations

from pathlib import Path

INDEX = Path(__file__).resolve().parents[2] / "miruku" / "api" / "static" / "index.html"


def html() -> str:
    """读一次 index.html，供各断言共用。"""
    return INDEX.read_text(encoding="utf-8")


def test_header_has_mock_badge() -> None:
    """页头必须有 Mock 徽标。"""
    text = html()
    assert 'id="chipMock"' in text
    assert "Mock 演示" in text


def test_version_chip_uses_app_version() -> None:
    """版本 chip 读应用版本，不许退回地区版本。"""
    text = html()
    assert "v.app_version" in text
    # 旧实现直接把地区标签当版本显示
    assert "setChip('chipVer', '版本', v.region_version" not in text


def test_model_chip_does_not_turn_green_just_for_key_present() -> None:
    """模型 chip 不能「填了 key 就绿」：未配 key 与鉴权失败要分开显示。"""
    text = html()
    assert "llm_key_present" in text
    assert "llm_last_error" in text
    assert "（未配 Key）" in text
    assert "鉴权失败" in text


def test_sse_error_uses_code_and_hint() -> None:
    """SSE 错误按 code 给分类文案，六类都要有。"""
    text = html()
    assert "data.code" in text and "data.hint" in text
    assert "errHeadline" in text
    for code in ("no_key", "auth", "rate_limit", "timeout", "network", "server"):
        assert code + ":" in text


def test_http_error_body_is_parsed() -> None:
    """HTTP 非 2xx 要解析 JSON body，不能只显示状态码。"""
    text = html()
    # 非 2xx 时要把服务端 JSON 的 code/detail 读出来，而不是直接当连接失败
    assert "payload.code" in text
    assert "JSON.parse(raw)" in text


def test_error_text_no_longer_hardcodes_uvicorn_port() -> None:
    """错误文案不许写死 uvicorn 的启动方式。"""
    text = html()
    assert "无法连接服务：请确认已运行 uv run uvicorn" not in text


def test_retry_does_not_duplicate_user_bubble() -> None:
    """重试复用原 user 气泡，只替换失败的 bot 气泡。"""
    text = html()
    assert "retryFrom" in text
    assert "ask(text, { retryFrom: bot.row })" in text
    assert "opts.retryFrom.remove()" in text


def test_new_chat_resets_server_session() -> None:
    """点「新对话」要同时清服务端会话，否则旧上下文永不释放。"""
    text = html()
    assert "/session/reset" in text
    assert "session_id: previous" in text


def test_stream_without_done_is_flagged_incomplete() -> None:
    """服务端没发 done 就结束流时，半段文本必须标成「可能不完整」，不能当完整回答。

    以前这里直接 finishTerminal()，用户看到的是一句被截断的话，毫无提示。
    """
    text = html()
    assert "没有收到结束标记" in text
    assert "回答可能不完整" in text
    # 旧实现在流结束时无条件收尾
    assert "if (!bot.finished && !bot.done) finishTerminal(bot);" not in text