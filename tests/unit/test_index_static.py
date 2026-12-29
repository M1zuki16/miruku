"""前端静态检查：只读 `index.html` 文本，没有浏览器也能拦住回归。

钉的是当前产品契约：左上角只有 Milk；左栏保留最小化的服务事实，不带状态卡、
圆点或章节标题；地区与离线调试收进设置，并与左栏地区同步；以及问答行为与视觉口径。
"""

from __future__ import annotations

import re
from pathlib import Path

INDEX = Path(__file__).resolve().parents[2] / "miruku" / "api" / "static" / "index.html"


def html() -> str:
    """读一次 index.html，供各断言共用。"""
    return INDEX.read_text(encoding="utf-8")


def test_header_is_milk_only_without_status_panel() -> None:
    """顶栏品牌位仍只有 Milk，状态改为无装饰信息栏，不残留旧状态卡 / chip。"""
    text = html()
    markup = text.split("<body>", 1)[1].split("<script>", 1)[0]
    header = markup.split('<header class="topbar">', 1)[1].split("</header>", 1)[0]
    assert '<div class="brand">\n    <h1>Milk</h1>\n  </div>' in header
    for removed in ("statusDock", "statusToggle", "chipSvc", "chipModel", "chipMock", "chipData", "chipVer", "statusChips"):
        assert removed not in header
    assert "系统状态" not in header and "Mock 演示" not in markup
    assert header.count("iconBtn") == 3
    assert 'id="suggestionHead"' not in markup and 'class="suggestionHead"' not in markup
    assert "可以这样问" not in markup and "点一下，填入输入框再改" not in markup


def test_region_and_offline_stub_live_in_settings() -> None:
    """地区选择与离线调试收进设置；服务端 Mock 状态仍会同步到设置里的开关。"""
    text = html()
    markup = text.split("<body>", 1)[1].split("<script>", 1)[0]
    settings = markup.split('<div class="settings" id="settings"', 1)[1].split("</div>\n\n", 1)[0]
    assert 'id="selRegion"' in settings and 'for="selRegion"' in settings
    for value, label in (("cn", "国服"), ("jp", "日服"), ("intl", "国际服"), ("usa", "美服"), ("all", "全部")):
        assert f'value="{value}"' in settings and label in settings
    assert 'id="mockToggle"' in settings
    assert "地区、口令与离线调试" in settings
    assert "页头会显示「Mock 演示」" not in settings
    assert "async function refreshServerMock()" in text
    assert "if (h.mock) { mockToggle.checked = true; state.mock = true; }" in text
    assert "syncMockNotice();" in text
    assert "region: regionSel.value" in text


def test_removed_status_runtime_has_no_dead_bindings() -> None:
    """旧状态卡与轮询代码不回流；只保留一次 /health 读取并填充干净的信息栏。"""
    text = html()
    script = text.split("<script>", 1)[1]
    for dead in ("setChip(", "setService(", "setMockBadge(", "setStatusExpanded(", "setModelChip(", "refreshStatus(", "schedulePoll(", "statusToggle", "statusDock"):
        assert dead not in script
    assert "setInterval(" not in script
    assert "await refreshServerMock();" in script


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
    assert "const old = opts.retryFrom" in text
    assert "conversation.messages.indexOf(oldRec)" in text
    assert "old.remove()" in text


def test_conversation_survives_refresh_in_tab_storage() -> None:
    """当前标签页的对话要落盘并恢复；存储的数据只是输入，不能当 HTML 注入。"""
    text = html()
    assert "CONVO_KEY = 'miruku.conversation'" in text
    assert "function saveConversationNow()" in text
    assert "function readStoredConversation()" in text
    assert "restoreConversation()" in text
    assert "(area === 'session' ? sessionStorage : localStorage).setItem(key, value)" in text
    # 离开页面时中止 fetch 不能被误报成服务故障并盖掉在途快照。
    assert "state.unloading = true" in text
    assert "if (state.unloading)" in text
    # 中断的工具步骤不能永久保持“进行中”。
    assert "页面刷新时这一步还没返回结果" in text
    # 存储中的动作只允许白名单，不接受任意按钮文案或类型。
    assert "er.actionLabel === '填写访问口令'" in text


def test_restored_error_keeps_partial_answer_and_headline() -> None:
    """已收到半截正文时也要保留错误标题，不能把不完整回答伪装成完整。"""
    text = html()
    assert ".msg.bot .bubble > .errTitle:not(:first-child)" in text
    assert "renderMarkdown(bot.raw) : ''" in text
    assert "回答可能不完整" in text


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


def test_maimai_layer_is_quiet_and_derived_from_real_table_values() -> None:
    """左上角仅 Milk 标题；舞萌识别只留在真实数据里，不补造成绩。"""
    text = html()
    # 用户明确否定了装饰性头像、圆环、眉题与副标题：左上角只允许一个 Milk 标题。
    assert 'class="railEmblem' not in text
    assert 'class="ringKey' not in text
    assert '八键判定环' not in text
    assert '<div class="logo"' not in text
    assert 'class="logo ' not in text
    assert ".railEmblem{" not in text
    assert ".logo{" not in text
    assert '<div class="brand">\n    <h1>Milk</h1>\n  </div>' in text
    assert 'class="brandKicker"' not in text and 'class="brandSub"' not in text
    assert 'class="brandText"' not in text
    assert "Maimai DX · Rating</p>" not in text
    assert "舞萌 DX · 谱面与 Rating 助手</p>" not in text
    assert ".brandKicker{" not in text and ".brandSub{" not in text
    # 五档索引色与文档口径一致；颜色只作难度索引签，不是全页换主题。
    for diff, color in (
        ("basic", "#6fd43d"),
        ("advanced", "#f8b709"),
        ("expert", "#ff818d"),
        ("master", "#9f51dc"),
    ):
        assert f"td.diff-{diff}{{--diff-paper:{color};" in text
    assert "td.diff-remaster{--diff-paper:#ffffff; --diff-edge:#b347d9}" in text
    # 等级表完整；低于 50%（D 档口径有差异）与超出 101% 的伪值不盖章。
    for floor in (
        "[100.5, 'SSS+'], [100, 'SSS'], [99.5, 'SS+'], [99, 'SS'],",
        "[98, 'S+'], [97, 'S'], [94, 'AAA'], [90, 'AA'], [80, 'A'],",
        "[75, 'BBB'], [70, 'BB'], [60, 'B'], [50, 'C']",
    ):
        assert floor in text
    assert "if (!Number.isFinite(value) || value < 50 || value > 101) return '';" in text
    # 只有规范列名 + 纯值才派生；不扫描说明段落，不往原始回答写内容。
    assert "const diff = /^(难度|difficulty)$/i.test(label) ? difficultyClass(text) : '';" in text
    assert "const rank = /^(达成率|achievement(?: rate)?)$/i.test(label) ? achievementRank(text) : '';" in text
    assert "const tdClass = diff ? ` class=\"has-diff ${diff}\"` : '';" in text
    assert "title=\"达成率 ${esc(text)} 对应评级 ${rank}\"" in text
    # 渲染仍是原回答的纯函数路径，不改写存储的 raw；徽标只是展示层派生。
    assert "renderMarkdown(bot.raw)" in text


def _style_text(text: str) -> str:
    """Return the inline stylesheet without comments (no browser needed)."""
    css = text.split("<style>", 1)[1].split("</style>", 1)[0]
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _effective(css: str, selector: str) -> dict[str, str]:
    """Resolve the last declaration for one exact selector.

    This deliberately small cascade reader is enough for the handful of
    legacy-vs-redesign collisions checked below: it honours source order and
    ``!important`` and models the one shorthand that resets an earlier longhand
    (``background`` resets ``background-image``).  Browser QA separately checks
    the computed styles and media-query-specific values.
    """
    props: dict[str, tuple[str, bool]] = {}
    for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        selectors = [part.strip() for part in match.group(1).split(",")]
        if selector not in selectors:
            continue
        for declaration in match.group(2).split(";"):
            if ":" not in declaration:
                continue
            name, value = (piece.strip() for piece in declaration.split(":", 1))
            important = value.endswith("!important")
            if important:
                value = value[: -len("!important")].strip()
            previous = props.get(name)
            if previous is not None and previous[1] and not important:
                continue
            props[name] = (value, important)
            if name == "background":
                previous_image = props.get("background-image")
                if not (previous_image is not None and previous_image[1] and not important):
                    props["background-image"] = ("none", important)
    return {name: value for name, (value, _important) in props.items()}


def test_redesign_markup_removes_ai_decorations_and_keeps_five_real_suggestions() -> None:
    """去 AI 味是删掉模板装饰，不是删掉可用的五条例句或 Milk 品牌位。"""
    text = html()
    markup = text.split("<body>", 1)[1].split("<script>", 1)[0]
    # 旧装饰节点和中英眉题文案不再出现在正文 DOM（旧 CSS 可留作死规则，但无节点可生效）。
    for dead in ("composerTag", "deskHead", "sugNo", "Question /", "Answer /"):
        assert dead not in markup
    welcome = markup.split('<section class="welcome" id="welcome">', 1)[1].split("</section>", 1)[0]
    # 五条例句仍是真实 data-q 查询按钮，可点击填入；欢迎区不再有 01–05 编号目录。
    assert welcome.count("data-q=") == 5
    for label in ("查谱面", "定数反查", "推分建议", "算 Rating", "理论上限"):
        assert f'<span class="label">{label}</span>' in welcome
    for number in ("01", "02", "03", "04", "05"):
        assert f">{number}<" not in welcome
    # 发送区直接由回底按钮 + 输入坞构成，不再带 .composerTag 文案位。
    composer = markup.split('<div class="composer">', 1)[1].split("</main>", 1)[0]
    assert 'id="toBottom"' in composer and 'class="inputWrap"' in composer
    assert "composerTag" not in composer
    assert '<div class="brand">\n    <h1>Milk</h1>\n  </div>' in markup
    assert 'class="brandKicker"' not in markup and 'class="brandSub"' not in markup


def test_redesign_neutralizes_body_before_eyebrow_and_main_grid_in_cascade() -> None:
    """旧 .body::before 的 Question/Answer 眉题和 main 竖网格必须被有效覆盖。"""
    text = html()
    css = _style_text(text)
    # 旧规则还在基础样式区，因此不能只断言字符串 'Question / 问' 不存在；
    # 要验证最后生效的 content/display 和 main 的最终背景图。
    assert '@content:"Question / 问"' in css or 'content:"Question / 问"' in css
    assert 'content:"Answer / 答"' in css
    assert 'linear-gradient(to right, var(--grid-line) 1px, transparent 1px)' in css
    body_before = _effective(css, ".body::before")
    assert body_before["content"] == "none"
    assert body_before["display"] == "none"
    for selector in (".msg.user .body::before", ".msg.bot .body::before"):
        assert _effective(css, selector)["content"] == "none"
    main = _effective(css, "main")
    assert main["background-image"] == "none"
    assert main["background"] == "var(--paper)"
    redesign = text.split("咪璐库 · 手帐精修", 1)[1]
    assert "main::before" not in css and "main:before" not in css
    # 装饰性背景渐变清零；唯一允许的 linear-gradient 是手机日志下缘的 mask 渐隐。
    assert "background:linear-gradient" not in redesign and "background-image:linear-gradient" not in redesign
    assert "mask-image:linear-gradient(to bottom,#000 calc(100% - 22px),transparent 100%)" in redesign
    # 非交互表行不再因 hover 整块变色（真正可点的按钮/链接才保留反馈）。
    assert ".bubble table.md tbody tr:hover td{background:transparent}" in redesign


def test_redesign_locks_paper_ink_cream_and_indigo_tokens() -> None:
    """深蓝桌垫 / 暖纸页 / 奶油 New / IKB 发送与强调色保持锁定。"""
    text = html()
    tokens = text.split("咪璐库 · 手帐精修", 1)[1].split("/* ---------- 基线 ---------- */", 1)[0]
    light, dark = tokens.split('html[data-theme="dark"]{', 1)
    for needle in (
        "--desk: #0a1f3d;",
        "--cream: #f6e7c8;",
        "--paper: #f2f1ec;",
        "--surface: #fbfaf5;",
        "--text: #0a1f3d;",
        "--accent: #002fa7;",
        "--accent-deep: #002477;",
        "--button: #002fa7;",
        "--code-bg: #0a1f3d;",
    ):
        assert needle in light
    for needle in (
        "--desk: #030c19;",
        "--paper: #071529;",
        "--surface: #10233f;",
        "--text: #f1eee3;",
        "--accent: #8daeff;",
        "--button: #2c56dc;",
        "--code-bg: #030b18;",
    ):
        assert needle in dark
    # 发送实心 IKB 只属于主操作；奶油色继续只给「新对话」。
    assert "#send{" in redesign_css(text) and "background:var(--button);" in redesign_css(text)
    assert "#btnNew{" in redesign_css(text) and "background:var(--cream);" in redesign_css(text)
    assert ".composerTag" not in redesign_css(text) and ".deskHead{" not in redesign_css(text)


def redesign_css(text: str) -> str:
    return text.split("咪璐库 · 手帐精修", 1)[1].split("</style>", 1)[0]


def test_redesign_radii_type_tokens_and_rail_padding_are_explicit() -> None:
    """新圆角/字体 token 与桌面 22px、手机 18px 的 rail padding 可被静态锁定。"""
    text = html()
    css = redesign_css(text)
    for needle in (
        "--radius-page: 26px; --radius-dock: 26px; --radius-card: 16px;",
        "--radius-control: 14px; --radius-field: 12px; --radius-tag: 6px;",
        "--radius-stamp: 5px; --radius-code: 18px; --radius-switch: 999px;",
        '--font-serif: "Noto Serif SC","Source Han Serif SC","Songti SC","STSong","SimSun",Georgia,serif;',
        '--font-sans: "Noto Sans SC","PingFang SC","Hiragino Sans GB","Microsoft YaHei UI","Microsoft YaHei",system-ui,sans-serif;',
        '--font-numeric: "Bahnschrift","DIN Alternate","DIN 2014","DIN Condensed","Roboto Condensed","Arial Narrow","Segoe UI",system-ui,sans-serif;',
        '--font-mono: "IBM Plex Mono","JetBrains Mono","Cascadia Mono","SFMono-Regular",Consolas,"Liberation Mono",monospace;',
        "padding:28px 22px 50px;",
        ":root{--page-pad:18px}",
        "padding:9px 18px 8px;",
        "border-radius:var(--radius-page);",
    ):
        assert needle in css
    # 曲名只在答案/曲名列回到衬线；界面标签与数值使用无衬线/数字字族。
    assert ".brand h1{" in css and "font-family:var(--font-serif);" in css
    assert ".bubble{" in css
    assert 'td[data-col="song"]' in css
    assert "font-family:var(--font-numeric);" in css


def test_redesign_keeps_locked_five_difficulty_tokens_and_rank_floors() -> None:
    """五档难度色（含 Re:MASTER 白底描边）与 14 档阈值锁死，设计层不得改口径。"""
    text = html()
    light = text.split("咪璐库 · 手帐精修", 1)[1].split('html[data-theme="dark"]{', 1)[0]
    for needle in (
        "--diff-basic: #6fd43d; --diff-advanced: #f8b709; --diff-expert: #ff818d;",
        "--diff-master: #9f51dc; --diff-remaster: #ffffff; --diff-remaster-edge: #b347d9;",
    ):
        assert needle in light
    # 原有精确 RANK_FLOORS 与 50–101 伪值保护仍保留，静态层再做一次守恒断言。
    assert "[100.5, 'SSS+'], [100, 'SSS'], [99.5, 'SS+'], [99, 'SS']," in text
    assert "[98, 'S+'], [97, 'S'], [94, 'AAA'], [90, 'AA'], [80, 'A']," in text
    assert "[75, 'BBB'], [70, 'BB'], [60, 'B'], [50, 'C']" in text
    assert "if (!Number.isFinite(value) || value < 50 || value > 101) return '';" in text
    # SSS/SSS+ 仍是唯一实底 IKB 评级章，暗色用同一组 token 反转前景，不造新等级。
    css = redesign_css(text)
    assert ".rankStamp.is-top{background:var(--accent); color:var(--paper); border-color:var(--accent)}" in css
    assert "RANK_FLOORS = [" in text


def test_redesign_mobile_score_ledger_uses_real_grid_markers_and_column_roles() -> None:
    """手机成绩账行靠展示层 columnKind 标记排成 CSS grid；不重算、不补造。"""
    text = html()
    css = redesign_css(text)
    mobile_start = css.index("@media (max-width:720px){")
    mobile = css[mobile_start:]
    for needle in (
        '@media (max-width:720px){',
        'display:grid; grid-template-columns:auto auto minmax(0,1fr) max-content;',
        'grid-template-areas:"song song song score" "diff req req score" "rate rate rate score";',
        ".bubble table.md[data-ledger=\"score\"] tbody tr{",
        'td[data-col="song"]{',
        'td[data-col="score"]{grid-area:score; align-self:center; justify-self:end; text-align:right; white-space:nowrap}',
        'td[data-col="diff"]{grid-area:diff; justify-self:start; align-self:center}',
        'td[data-col="rate"]{',
        ".bubble table.md[data-ledger=\"score\"] .rankStamp{font-size:12px; line-height:18px; padding:0 6px; margin-left:6px}",
        ".composer.has-jump{padding-top:52px}",
        ".composer > .toBottom{right:14px; top:4px}",
        "font-size:28px; font-weight:700;",
        "font-size:19px; font-weight:700;",
    ):
        assert needle in mobile
    # 普通未知表仍用竖向 id/value 卡回退，不伪装成成绩账行。
    assert ".bubble table.md[data-ledger=\"score\"]{" not in mobile.split("/* 普通未知表", 1)[1].split("/* 已识别的成绩回执", 1)[0]
    # 展示层只加列角色/账行标记；不新增算术或虚构值。
    assert "function columnKind(label, index){" in text
    assert "data-col=\"${kinds[i]}\"" in text
    assert "data-col=\"${col}\" data-role=\"${role}\"" in text
    assert "data-ledger=\"score\"" in text
    # 评级仍走原来的派生函数，不在展示层换一套阈值。
    assert "achievementRank(text)" in text and "difficultyClass(text)" in text


def test_polish_prompt_index_wide_table_tool_icons_and_mobile_actions() -> None:
    """第三轮精修：目录面板、宽表保底、SVG 工具态、账卡边色与手机操作分组。"""
    text = html()
    css = redesign_css(text)
    assert "inset 3px" not in css
    for needle in (
        "border-radius:18px;",
        'content:"填入";',
        ".suggestions button + button::before{",
        ".suggestions button::after{display:none}",
        ".sugHint{display:none}",
        ".tableRegion{max-width:100%; margin:20px 0}",
        "overflow-x:auto; overflow-y:hidden; border:1px solid var(--rule); border-radius:var(--radius-card);",
        "width:100%; min-width:calc(var(--table-cols,6) * 138px); max-width:none;",
        "position:sticky; left:0; z-index:1; min-width:176px; max-width:236px; box-shadow:1px 0 0 var(--rule);",
        '.tableScroll.is-wide > table.md.md-wide td[data-role="compact"]{white-space:nowrap; overflow-wrap:normal; word-break:keep-all}',
        ".tableHint{display:none}",
        ".tool.ok::before, .tool.fail::before{content:none; display:none}",
        ".toolIco{",
        "background:var(--bad-wash); color:var(--bad-deep);",
        ".toolReason::before{content:\"\"; display:inline-block; width:6px; height:6px;",
        "border:1.5px solid var(--text-3); border-radius:var(--radius-switch); background:var(--paper-2);",
        "box-shadow:0 0 0 1px var(--text-3),0 1px 2px rgba(4,14,32,.25);",
        ".metaActions{display:inline-flex; align-items:center; gap:0; flex:0 0 auto}",
        ".composer.has-jump{padding-top:54px}",
        ".composer.has-jump{padding-top:52px}",
        "#log.can-jump{-webkit-mask-image:linear-gradient(to bottom,#000 calc(100% - 22px),transparent 100%); mask-image:linear-gradient(to bottom,#000 calc(100% - 22px),transparent 100%)}",
        ".msg.bot .meta .metaActions{margin-left:auto}",
        "tbody tr:has(td.diff-master){border-color:color-mix(in srgb,var(--diff-master) 44%,var(--rule))}",
    ):
        assert needle in css, needle
    mobile = css[css.index("@media (max-width:720px){"):]
    assert ".suggestions{gap:0; margin-top:14px}" in mobile and ".suggestions button{min-height:54px; padding:7px 12px; gap:0; border-radius:0}" in mobile
    for needle in (
        "const isMetricText = text => /\\d/.test(text) && text.length <= 28 && !/[\\u4e00-\\u9fff]{2,}/.test(text);",
        "const isWide = !isScoreLedger && headers.length >= 6 && !isNarrow();",
        "function syncWideTables(){",
        "if (cols < 6) return;",
        "table.classList.remove('md-wide');",
        "region.parentNode.insertBefore(table, region);",
        "table.style.setProperty('--table-cols', String(cols));",
        "scroller.tabIndex = 0;",
        "scroller.setAttribute('role', 'region');",
        "function onNarrowChange(){ syncPlaceholder(); syncWideTables(); }",
        "narrowQuery.addEventListener('change', onNarrowChange)",
        "const role = i === 0 ? 'primary' : (numeric ? 'metric' : (text.length <= 12 ? 'compact' : 'detail'));",
        'class="tableScroll is-wide" tabindex="0" role="region"',
        "const tableHtml = `<table class=\"md${isWide ? ' md-wide' : ''}\"",
        '${isWide ? ` style="--table-cols:${headers.length}"` : \'\'}',
        "共 ${headers.length} 列，可左右滑动查看",
        "const TOOL_ICON_PATHS = {",
        "if (!TOOL_ICON_PATHS[status]) return;",
        'class="toolIco" viewBox="0 0 16 16"',
        "function metaActions(meta){",
        "metaActions(bot.meta).appendChild(retryBtn);",
        "metaActions(bot.meta).appendChild(btn);",
        "log.classList.toggle('can-jump', show);",
    ):
        assert needle in text, needle


def test_cleanup_removes_status_card_extra_copy_and_aligns_dock_to_rail() -> None:
    """标注整改：去掉状态卡装饰、补齐小字后，五条例句直接开始；操作卡与输入坞同上下沿。"""
    text = html()
    css = redesign_css(text)
    for needle in (
        "padding:28px 22px 50px;",
        "display:grid; grid-template-columns:1fr 1fr; gap:5px 8px; margin-top:auto; padding-top:22px; flex:0 0 auto;",
        "display:flex; flex-direction:column; gap:0; margin-top:16px; border:1px solid var(--rule); border-radius:18px;",
        "gap:0; margin-top:14px}",
        "grid-template-areas:\"brand . actions\" \"facts facts facts\";",
        "display:grid; align-items:center; row-gap:8px; padding:10px 16px; flex:0 0 auto; overflow:visible; background:var(--desk);",
        "padding:9px 18px 8px; row-gap:7px}",
        ".selectWrap{position:relative; min-width:0}",
        "#selRegion{",
    ):
        assert needle in css, needle
    assert ".suggestionHead" not in css and ".sugTitle" not in css
    assert "#statusDock" not in css and ".statusToggle" not in css


def test_status_facts_restored_as_plain_information_without_card_decor() -> None:
    """纠偏：恢复服务 / 模型 / 数据 / 版本 / 地区五项关键事实，但不用卡片、圆点或分组标题。"""
    text = html()
    header = text.split('<header class="topbar">', 1)[1].split("</header>", 1)[0]
    css = redesign_css(text)
    assert 'id="statusFacts"' in header
    for label in ("服务", "模型", "数据", "版本", "地区"):
        assert f"<dt>{label}</dt>" in header
    for fact_id in ("factService", "factModel", "factData", "factVer", "factRegion"):
        assert f'id="{fact_id}"' in header
    assert "系统状态" not in header and "railLabel" not in header
    for old_decor in ("statusDock", "statusToggle", "chipSvc", "chipModel", "chipData", "chipVer", "class=\"dot\"", "Mock 演示"):
        assert old_decor not in header
    # 信息栏是可读的无底色排版，不是把旧卡片隐藏或复制回来。
    for rule in (
        ".statusFacts{margin:34px 4px 0; display:grid; gap:12px; align-content:start; min-width:0}",
        ".statusFacts .fact{display:grid; grid-template-columns:auto minmax(0,1fr); align-items:baseline; gap:14px; min-width:0}",
        ".statusFacts dd[data-state=\"ok\"]{color:var(--rail-ok)}",
        ".statusFacts dd[data-state=\"bad\"]{color:var(--rail-bad)}",
        "grid-template-areas:\"brand . actions\" \"facts facts facts\";",
        "grid-template-areas:\"svc model ver\" \"data data region\";",
    ):
        assert rule in css, rule
    assert ".statusDock" not in css and ".chip{" not in css and ".railLabel" not in css
    # 数据只从 /health 真实返回渲染；失败时明确显示未连接 / —，不保留假在线。
    for needle in (
        "function setFact(node, value, tone){",
        "setFact(factService, online ? '在线' : '断开', online ? 'ok' : 'bad');",
        "setFact(factData, Number.isFinite(songs) && Number.isFinite(sheets) ? songs + ' 曲 / ' + sheets + ' 谱' : '—', Number.isFinite(songs) && Number.isFinite(sheets) ? '' : 'warn');",
        "setFact(factVer, h.app_version ? 'v' + h.app_version : '—', h.app_version ? '' : 'warn');",
        "setFact(factService, '未连接', 'bad');",
        "setFact(factService, '未启动', 'warn');",
        "const picked = regionSel.options[regionSel.selectedIndex];",
        "setFact(factRegion, picked ? picked.textContent : '—');",
    ):
        assert needle in text, needle
    # 左栏地区只读，随设置里的 selRegion 同步；沿用原 localStorage key 与 region 提交字段。
    assert "regionSel.addEventListener('change', () => applyRegion(regionSel.value));" in text
    assert "region: regionSel.value" in text
    assert "store.write('local', REGION_KEY, valid);" in text


def test_mock_mode_is_disclosed_in_foot_without_restoring_header_status() -> None:
    """Mock 仍必须在正常视野里诚实标明，不能只藏在设置开关里。"""
    text = html()
    script = text.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    assert "系统状态" not in text.split("<main", 1)[0]
    for needle in (
        "const sessionHint = $('#sessionHint');",
        "function syncMockNotice(){",
        "Mock 离线演示 · 回答为固定文案，不调用模型",
        "数字由本地程序算 · 不靠模型记",
        "if (h.mock) { mockToggle.checked = true; state.mock = true; }",
        "syncMockNotice();",
    ):
        assert needle in script, needle
    # 默认（非 Mock）HTML 仍显示信任说明；只有启用 Mock 后 JS 才替换为演示警示。
    assert '<span id="sessionHint">数字由本地程序算 · 不靠模型记</span>' in text
    assert "Mock 离线演示" not in text.split("<script>", 1)[0]


def test_redesign_reduced_motion_and_external_requests_policy_static() -> None:
    """减少动态规则存在；页面仍只用内嵌/本地资源，无外链字体或图片。"""
    text = html()
    css = redesign_css(text)
    assert "@media (prefers-reduced-motion:reduce){" in css
    assert "animation-duration:.001ms !important" in css
    assert ".msg{animation:none !important}" in css
    assert ".tool.run::before, .bubble.typing .dots i{animation:none !important}" in css
    # 字体栈零外网请求；样式表不得出现 url(http…) / @import。
    markup = text.split("<body>", 1)[1].split("<script>", 1)[0]
    assert "fonts.googleapis" not in css and "fonts.gstatic" not in css
    assert "@import" not in css
    assert "<link " not in markup
    assert "<img" not in markup
