---
name: Miruku
description: 咪璐库（舞萌 DX 谱面、成绩与练习助手）的 Operate 模式纸页设计系统：深海军蓝桌垫、暖纸页、真实成绩与克制工具脚注。
colors:
  desk: "#0a1f3d"
  desk-dark: "#030c19"
  rail-bg: "#0a1f3d"
  rail-bg-dark: "#030c19"
  paper: "#f2f1ec"
  paper-dark: "#071529"
  paper-2: "#e8e8e1"
  paper-2-dark: "#0d203a"
  surface: "#fbfaf5"
  surface-dark: "#10233f"
  ink: "#0a1f3d"
  ink-dark: "#f1eee3"
  text-2: "#354963"
  text-2-dark: "#bcc9da"
  text-3: "#56657a"
  text-3-dark: "#9bacc4"
  accent: "#002fa7"
  accent-dark: "#8daeff"
  accent-wash: "#dfe7f4"
  accent-wash-dark: "#142b4d"
  cream: "#f6e7c8"
  cream-hover: "#ffefd1"
  cream-ink: "#0a1f3d"
  on-accent: "#ffffff"
  button: "#002fa7"
  button-hover: "#0a1f3d"
  button-dark: "#2c56dc"
  button-hover-dark: "#416bea"
  rail-text: "#f4f1e7"
  rail-muted: "#b4c2d6"
  rail-muted-dark: "#b1c1d8"
  rail-card: "rgba(255,255,255,.07)"
  rail-card-border: "rgba(255,255,255,.11)"
  rail-focus: "#9fbcff"
  rail-ok: "#77dfbd"
  rail-warn: "#ffd166"
  rail-bad: "#ff9a86"
  code-bg: "#0a1f3d"
  code-bg-dark: "#030b18"
  code-ink: "#eff3fa"
  code-ink-dark: "#edf2fb"
  ok: "#0b7654"
  warn: "#8b5c00"
  bad: "#aa2a21"
  bad-wash: "#f8e6e1"
  bad-deep: "#7f1c16"
  diff-basic: "#6fd43d"
  diff-advanced: "#f8b709"
  diff-expert: "#ff818d"
  diff-master: "#9f51dc"
  diff-remaster: "#ffffff"
  diff-remaster-edge: "#b347d9"
typography:
  brand:
    fontFamily: "Noto Serif SC, Source Han Serif SC, Songti SC, STSong, SimSun, Georgia, serif"
    fontSize: 38px
    fontWeight: 700
    lineHeight: 1
    letterSpacing: 0.01em
  title:
    fontFamily: "Noto Sans SC, PingFang SC, Hiragino Sans GB, Microsoft YaHei UI, Microsoft YaHei, system-ui, sans-serif"
    fontSize: 30px
    fontWeight: 700
    lineHeight: 1.35
    letterSpacing: 0.005em
  body:
    fontFamily: "Noto Serif SC, Source Han Serif SC, Songti SC, STSong, SimSun, Georgia, serif"
    fontSize: 17.5px
    fontWeight: 400
    lineHeight: 1.88
    letterSpacing: 0.01em
  label:
    fontFamily: "Noto Sans SC, PingFang SC, Hiragino Sans GB, Microsoft YaHei UI, Microsoft YaHei, system-ui, sans-serif"
    fontSize: 15px
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: 0.01em
  question:
    fontFamily: "Noto Sans SC, PingFang SC, Hiragino Sans GB, Microsoft YaHei UI, Microsoft YaHei, system-ui, sans-serif"
    fontSize: 15.5px
    fontWeight: 500
    lineHeight: 1.7
    letterSpacing: 0
  button:
    fontFamily: "Noto Sans SC, PingFang SC, Hiragino Sans GB, Microsoft YaHei UI, Microsoft YaHei, system-ui, sans-serif"
    fontSize: 13px
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: 0.02em
  table:
    fontFamily: "Noto Sans SC, PingFang SC, Hiragino Sans GB, Microsoft YaHei UI, Microsoft YaHei, system-ui, sans-serif"
    fontSize: 13.5px
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: 0.01em
  numeric:
    fontFamily: "Bahnschrift, DIN Alternate, DIN 2014, Roboto Condensed, Arial Narrow, system-ui, sans-serif"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: 0.01em
rounded:
  page: 26px
  dock: 26px
  card: 16px
  control: 14px
  field: 12px
  tag: 6px
  stamp: 5px
  code: 18px
spacing:
  "2xs": 4px
  xs: 8px
  sm: 12px
  md: 16px
  lg: 24px
  xl: 32px
  "2xl": 40px
  "3xl": 48px
  "4xl": 64px
components:
  button-new:
    backgroundColor: "{colors.cream}"
    textColor: "{colors.cream-ink}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    height: 48px
    padding: "0 18px"
  button-send:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    typography: "{typography.button}"
    rounded: "{rounded.control}"
    height: 44px
    padding: "0 18px"
  status-card:
    backgroundColor: "{colors.rail-card}"
    textColor: "{colors.rail-text}"
    rounded: "{rounded.card}"
    padding: "12px 14px 8px"
  suggestion-row:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    height: 54px
    padding: "9px 12px"
  question-note:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.question}"
    rounded: "{rounded.control}"
    padding: "10px 14px"
  score-table:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.table}"
    rounded: "{rounded.card}"
  rank-stamp:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.on-accent}"
    typography: "{typography.numeric}"
    rounded: "{rounded.stamp}"
    padding: "0 7px"
    height: 24px
  composer-dock:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.dock}"
    padding: "12px 12px 8px 16px"
---

# 咪璐库 · DESIGN.md

> Operate 模式的可执行设计规范（P0 重塑，2026-12-29）。本文件是 ui-builder 的实现依据，也是 verifier 的验收依据；产品事实见 [PRODUCT.md](PRODUCT.md)，现状审计见 [AUDIT.md](reports/redesign-20261229/AUDIT.md)，取舍与计算记录见 [DESIGN-NOTES.md](reports/redesign-20261229/DESIGN-NOTES.md)。
>
> 规范中的“通过/比值”是设计目标或已计算的 token 对比度，不是声称页面实现已经通过；最终以实测为准。
>
> **2026-12-29 10:10 当前口径（v1.3 · 关键事实恢复，终稿）**：本文件是 P0 重塑时的完整设计规范；其中关于旧 `statusDock`、移动端 `statusToggle`、可见快捷键小字、五条独立胶囊、以及 v1.2 曾删除全部左栏状态的条目，均已被后续增补覆盖。阅读顺序应为：先看本页末尾「精修增补（v1.1）」→「终版增补（v1.2）」→「v1.3 增补：去装饰、留事实」；冲突时以 v1.3 为准。当前实测与最终 hash 见 [QA.md](reports/redesign-20261229/QA.md) §14 与 [REPORT.md](reports/redesign-20261229/REPORT.md)。

## Overview

**设计论点：把“表演性编辑杂志”改成“柔和的纸页应用 + 真实的舞萌成绩手帐”。**

咪璐库的现有页面已经有真正值得保留的资产：暖纸、深海军蓝、IKB 蓝、衬线正文、由真实数据派生的难度签与评级章、把算式单独拎出来的验算纸，以及左上唯一、精确的 `Milk`。问题不在“太像 AI 的通用紫色渐变”，而在**编辑设计角色扮演**——输入框顶着 `ASK A QUESTION / 提问`，每条消息前有 `Question / 问`、`Answer / 答`，欢迎页用广告排比和 `01–05` 编号装成专题目录，工具轨迹做成彩色胶囊，真代码块整条顶栏刷成 IKB 实心蓝。这些东西不承载舞萌语义，只是在扮演“精雕细琢的 AI 杂志”。

这轮重塑做三件事：

1. **换承托，不换灵魂。** 深海军蓝退到桌垫，暖纸成为一张带 26px 圆角的真实页面；主区域去掉装饰竖账线，侧栏状态收进柔和的深蓝浮层卡，底部“新对话”用奶油色实心主按钮，让整个应用像放在桌上的纸页，而不是一份排好的专题稿。
2. **让数据成为主角。** 问题是一张简短便签，回答是衬线正文主角；真实成绩表更宽、更安静，数字右对齐并用 Bahnschrift/DIN 风数字站起来，难度是只在真实谱面数据上出现的高对比彩色签，评级章至少 12px、带一点点真实的盖印倾角；手机把曲名、Rating、达成率与评级排成有主次的成绩卡。
3. **把仪式感删干净，把诚实留下。** 删除编号、眉题、小方块、广告排比、工具胶囊、整条蓝顶栏；工具变成低噪的“核对脚注”进度行，但 `已完成 / 未成功 / 失败原因 / 重试` 全部保留。验算纸仍是浅洗蓝纸片，只有真代码才用沉静的深墨块。

**Surface mode：Operate。** 用户带着一个具体的算分或查谱问题来，界面应当让人熟悉、安静、能迅速行动。每个视图只有一个最醒目的主行动：深蓝导航里是奶油色「新对话」，纸页输入坞里是 IKB「发送」。不靠大 hero、章节编号、英文眉题、滚动入场编排来“营造体验”。

**本轮仅 P0。** 不实现依赖新工具语义解析的 K6 推分标尺、K7 练习处方笺、K8 B15/B35 双账页；不新增后端接口、构建步骤、依赖、外部字体/图片/脚本，不伪造成绩或进度。详见 [Known Gaps](#known-gaps)。

### 参考来源的取舍

| 来源 | 借什么 | 不借什么 |
| --- | --- | --- |
| `claude` | 暖底 + 深墨、单一克制的强调色、真代码块才用深底、真实表格承载数据、衬线只给阅读内容 | 珊瑚色、超大 sans hero、营销区块、装饰插画 |
| `linear.app` | 强调色只给主行动/焦点/最高荣誉；用层次、发丝线和字重而不是阴影堆叠建立秩序；数字用等宽数字并右对齐 | 暗黑唯一主题、lavender、胶囊按钮、发光、负字距标题 |
| `todoist` | 安静的纸面、单屏单一主行动、选中态用浅洗色、勾选/完成语义清楚 | 手写字体、插画、马卡龙贴纸、大面积圆角卡片堆叠、红色主按钮 |

设计参考原文只用于结构对照；本轮所有具体数值以下文 token 与组件规格为准。

### Change Inventory（保留 / 修改 / 删除）

源码基线：[miruku/api/static/index.html](miruku/api/static/index.html)（SHA-256 `1d068a78eda98c95b0660fe5dbcf1a5754d607b7d3bb921f8ac2cb95ff582141`）。行号指该基线，方便定位；实现以选择器与描述为准。

| 动作 | 目标 | 要求 |
| --- | --- | --- |
| **删除 DOM** | `<span class="composerTag" aria-hidden="true">Ask a question / 提问</span>`（约 :925）及 `.composer` 内对应节点 | 输入坞不再有任何越界标签；同时删 `.composerTag` 全部 CSS（约 :547、:789） |
| **删除 DOM** | `.deskHead` 整条纯“对话”栏（约 :878）及 CSS/响应式规则（约 :290、:726、:732） | 纸页 `.main` 直接从日志内容开始，不留 52px 空标题栏 |
| **删除 DOM/CSS** | `.body::before` 及 `Question / 问`、`Answer / 答` 内容（约 :358–363、:751） | 不再用伪元素输出任何角色眉题 |
| **删除 DOM/CSS** | 欢迎区 `.sugNo`（01–05）、`.sugMeta`、`.sugArrow`（或当前箭头 svg）、`.sugTitle` 前的蓝色小方块 | 不显示序号、说明性 meta、装饰箭头；保留五条按钮本身及原始 `data-q`、标签、描述 |
| **删除/替换 CSS** | `.main` 竖向账线背景；`body::before` 等编辑装饰；`.railLabel` 的高饱和蓝色装饰样式 | 主区域纯暖纸；`.railLabel` 降为安静小标题，不再是强调色 |
| **删除 CSS** | `.composerTag`；`.codeBar` 的 IKB 实心背景；工具胶囊的边框/背景/菱形装饰；`tbody tr:hover` 假悬停；全局 `:focus-visible{border-radius:0}` | 代码栏透明、工具变脚注、非交互行不响应 hover；焦点圆角继承控件形状 |
| **删除规则/标记** | `--grid-line` 及 `background-size:84px 100%` 竖线；`--content-max:1000px` 改为 1040px；`--font-serif` 用于 UI/欢迎/问题/输入框/头像等规则 | 衬线只留 `Milk`、回答正文、真实曲名；界面标题用 sans |
| **修改** | 壳层：`body / header.topbar / main`；rail 状态卡、按钮；主题变量；圆角、阴影、字体族 | 深蓝桌垫 + 大圆角纸页；状态卡圆角 16、`rgba(255,255,255,.07)`；New 奶油实心；其余次级 |
| **修改** | 欢迎区 `.welcome`、`.heroLead`、`.heroSub`、`.sugTitle`、`.suggestion` | 新中文标题/副句；五行例句条，无编号；手机首屏 5/5 |
| **修改** | 消息 `.msg/.avatar/.body/.bubble`；表格桌面与手机；难度签；评级章；工具；代码/验算；元信息与错误 | 按 Components；仅加展示属性 `data-col` / `data-ledger` 与 CSS，不改业务计算或数据文本 |
| **修改** | 输入坞 `.composer/.inputWrap/textarea/按钮/脚注`；设置面板；移动端 header | 浮起纸卡半径 26、清晰焦点环、安全区、44px、foot 在阅读态仍可见 |
| **新增（仅展示）** | `flushTable` 给识别到的表头/单元格加 `data-col`，含 `score` 列且含 `song` 列的表加 `data-ledger="score"` | 纯呈现层 gating；未知表格/列自动走普通表格与旧手机回退；不改任何单元格文本或计算 |
| **必须保留** | 精确 Milk DOM；全部 ID/data-q/SSE/sessionStorage/主题键/交互/测试锁定字面量；难度五色与 14 档评级规则；`验算 / 代入` 与 `代码` | 见 Preserved Contracts 与测试锁定清单 |

## Design Tokens

**复制这份变量到 CSS 顶部，替换旧色/旧几何 `:root`；暗色只覆盖下表中的颜色/阴影 token。** 现有变量名尽可能沿用，减少 JS/CSS 引用风险；新增 `--font-numeric`、`--cream*`、`--rail-card*`、`--shadow-page/dock/note`、`--space-*`、圆角 token。

```css
:root{
  color-scheme: light;
  /* width & spacing */
  --rail-w: clamp(272px, 21vw, 300px);
  --page-gap: 12px;
  --page-pad: clamp(24px, 3.4vw, 48px);
  --content-max: 1040px;
  --answer-max: 780px;
  --prose-max: 38em;
  --space-2xs: 4px; --space-xs: 8px; --space-sm: 12px; --space-md: 16px;
  --space-lg: 24px; --space-xl: 32px; --space-2xl: 40px; --space-3xl: 48px; --space-4xl: 64px;

  /* desk / rail */
  --desk: #0a1f3d;
  --rail-bg: #0a1f3d;
  --rail-text: #f4f1e7;
  --rail-muted: #b4c2d6;
  --rail-rule: rgba(244,241,231,.2);
  --rail-hair: rgba(244,241,231,.10);
  --rail-accent: #9fbcff;
  --rail-focus: #9fbcff;
  --rail-ok: #77dfbd; --rail-warn: #ffd166; --rail-bad: #ff9a86;
  --rail-card: rgba(255,255,255,.07);
  --rail-card-border: rgba(255,255,255,.11);
  --rail-card-hover: rgba(255,255,255,.11);
  --rail-hover: rgba(255,255,255,.07);

  /* cream primary (rail only) */
  --cream: #f6e7c8;
  --cream-hover: #ffefd1;
  --cream-ink: #0a1f3d;

  /* paper / surfaces */
  --paper: #f2f1ec;
  --paper-2: #e8e8e1;
  --surface: #fbfaf5;
  --text: #0a1f3d;
  --text-2: #354963;
  --text-3: #56657a;
  --placeholder: #52637a;
  --rule: rgba(10,31,61,.16);
  --rule-strong: rgba(10,31,61,.38);
  --accent: #002fa7;
  --accent-deep: #002477;
  --accent-wash: #dfe7f4;
  --accent-soft: rgba(0,47,167,.12);
  --on-accent: #ffffff;
  --button: #002fa7;
  --button-hover: #0a1f3d;
  --focus: #002fa7;
  --focus-rail: #9fbcff;
  --focus-halo: rgba(0,47,167,.24);

  /* true code (recessed ink) */
  --code-bg: #0a1f3d;
  --code-ink: #eff3fa;
  --code-muted: #9fb3d1;
  --code-rule: rgba(255,255,255,.14);

  /* semantic state */
  --ok: #0b7654; --warn: #8b5c00; --bad: #aa2a21;
  --bad-wash: #f8e6e1; --bad-deep: #7f1c16;
  --bad-rule: rgba(170,42,33,.42);
  --sel: #cfdcff;

  /* real-data-only difficulty colour (locked hexes) */
  --diff-basic: #6fd43d; --diff-advanced: #f8b709; --diff-expert: #ff818d;
  --diff-master: #9f51dc; --diff-remaster: #ffffff; --diff-remaster-edge: #b347d9;

  /* shapes */
  --radius-page: 26px; --radius-dock: 26px; --radius-card: 16px;
  --radius-control: 14px; --radius-field: 12px; --radius-tag: 6px;
  --radius-stamp: 5px; --radius-code: 18px;

  /* elevation */
  --shadow-page: 0 18px 44px -22px rgba(4,14,32,.5), 0 2px 8px rgba(4,14,32,.10);
  --shadow-dock: 0 12px 30px -18px rgba(4,14,32,.42), 0 2px 6px rgba(4,14,32,.06);
  --shadow-note: 0 2px 8px rgba(4,14,32,.06);
  --panel-shadow: 0 18px 44px rgba(7,17,41,.24);
  --float-shadow: 0 8px 20px -8px rgba(7,17,41,.42);

  /* motion */
  --ease: cubic-bezier(.2,.65,.25,1);
  --dur-fast: 140ms; --dur-base: 200ms; --dur-enter: 220ms;

  /* local/system fonts only — zero network requests */
  --font-serif: "Noto Serif SC","Source Han Serif SC","Songti SC","STSong","SimSun",Georgia,serif;
  --font-sans: "Noto Sans SC","PingFang SC","Hiragino Sans GB","Microsoft YaHei UI","Microsoft YaHei",system-ui,sans-serif;
  --font-numeric: "Bahnschrift","DIN Alternate","DIN 2014","DIN Condensed","Roboto Condensed","Arial Narrow","Segoe UI",system-ui,sans-serif;
  --font-mono: "IBM Plex Mono","JetBrains Mono","Cascadia Mono","SFMono-Regular",Consolas,"Liberation Mono",monospace;
}

html[data-theme="dark"]{
  color-scheme: dark;
  --desk: #030c19;
  --rail-bg: #030c19;
  --rail-text: #f4f1e7;
  --rail-muted: #b1c1d8;
  --rail-rule: rgba(244,241,231,.19);
  --rail-hair: rgba(244,241,231,.10);
  --rail-accent: #9fbcff;
  --rail-focus: #9fbcff;
  --rail-ok: #78dfbd; --rail-warn: #f4cd76; --rail-bad: #ff9a87;
  --rail-card: rgba(255,255,255,.07);
  --rail-card-border: rgba(255,255,255,.11);
  --rail-card-hover: rgba(255,255,255,.11);
  --rail-hover: rgba(255,255,255,.07);
  --cream: #f6e7c8; --cream-hover: #ffefd1; --cream-ink: #0a1f3d;

  --paper: #071529;
  --paper-2: #0d203a;
  --surface: #10233f;
  --text: #f1eee3;
  --text-2: #bcc9da;
  --text-3: #9bacc4;
  --placeholder: #a8b8cd;
  --rule: rgba(238,242,248,.16);
  --rule-strong: rgba(238,242,248,.36);
  --accent: #8daeff;
  --accent-deep: #b9ccff;
  --accent-wash: #142b4d;
  --accent-soft: rgba(112,151,255,.16);
  --on-accent: #ffffff;
  --button: #2c56dc;
  --button-hover: #416bea;
  --focus: #8daeff;
  --focus-rail: #9fbcff;
  --focus-halo: rgba(141,174,255,.34);

  --code-bg: #030b18;
  --code-ink: #edf2fb;
  --code-muted: #9eb3d3;
  --code-rule: rgba(238,242,248,.10);

  --ok: #72d7b3; --warn: #ecc36b; --bad: #ff9a8a;
  --bad-wash: rgba(190,60,45,.2); --bad-deep: #ffd0c7;
  --bad-rule: rgba(255,154,138,.45);
  --sel: #244576;

  --shadow-page: 0 22px 52px -22px rgba(0,0,0,.8), 0 0 0 1px rgba(238,242,248,.06);
  --shadow-dock: 0 14px 32px -18px rgba(0,0,0,.72), 0 0 0 1px rgba(238,242,248,.05);
  --shadow-note: 0 2px 8px rgba(0,0,0,.24);
  --panel-shadow: 0 18px 44px rgba(0,0,0,.46);
  --float-shadow: 0 8px 22px -8px rgba(0,0,0,.62);
}
```

- **不在暗色覆盖的 token**：圆角、间距、字体、动效、难度五色 `--diff-*`（签名色在所有主题一致）。
- 旧的 `--grid-line` 不再定义、不再引用；`--sel`、`--warn` 等保留变量名，防止现有 JS/样式引用断裂。
- **全局焦点基线**：`a:focus-visible, button:focus-visible, select:focus-visible, textarea:focus-visible, input:focus-visible, [tabindex]:focus-visible { outline: 2px solid var(--focus); outline-offset: 3px; }`；深蓝底（`.topbar` 内）用 `outline-color: var(--focus-rail)`；`.code:not(.calc)` 内用 `outline-color: var(--rail-focus)`。**不要**在焦点规则里写 `border-radius:0`。输入坞用 `:focus-within` 提供外环（见组件），textarea 自身保持既有隐藏 outline 的写法，避免双环。
- **选中**：`::selection{background:var(--sel);color:var(--text)}`。

## Colors

暗色不是机械反色：亮色主题是**深海军蓝桌垫上放暖纸**；暗色主题仍是同一本墨蓝纸本，桌垫更深（`#030c19`）、纸面略抬亮（`#071529`）、纸面内的卡片/输入坞再抬一层（`#10233f`）。所有暗色文本保留暖调 off-white，不使用纯黑底 + 纯白字 + 紫渐变。

### 角色表（亮 / 暗）

| 角色 | CSS token | 亮色 | 暗色 | 用在哪里 / 不用在哪里 |
| --- | --- | --- | --- | --- |
| 桌垫 / 导航底 | `--desk` / `--rail-bg` | `#0a1f3d` | `#030c19` | `body` 背景与 `header.topbar`；形成纸页外深蓝边。不用于纸面内的大段正文 |
| 暖纸页 | `--paper` | `#f2f1ec` | `#071529` | `main` 纸页；正文主体底色。保留品牌资产 |
| 次纸面 | `--paper-2` | `#e8e8e1` | `#0d203a` | 表头底色、发送禁用底、输入/按压浅层次 |
| 浮起纸面 | `--surface` | `#fbfaf5` | `#10233f` | 提问便签、输入坞、设置面板、成绩表纸面、例句条。暗色中比 `--paper` 更亮 |
| 主墨色 | `--text` | `#0a1f3d` | `#f1eee3` | 纸页上的正文、标题、数字；不是导航文字 |
| 次墨色 | `--text-2` | `#354963` | `#bcc9da` | 辅助说明、表头、标签未选/状态次要文字 |
| 第三墨色 | `--text-3` | `#56657a` | `#9bacc4` | 元信息、时间、字数、脚注、占位说明；不用于长正文 |
| 占位 | `--placeholder` | `#52637a` | `#a8b8cd` | textarea placeholder；对比度须 ≥4.5 |
| 发丝线 | `--rule` | `rgba(10,31,61,.16)` | `rgba(238,242,248,.16)` | 分隔线、表格内发丝线、卡片边；仅装饰性分隔 |
| 强边线 | `--rule-strong` | `rgba(10,31,61,.38)` | `rgba(238,242,248,.36)` | 输入框、提问便签、功能按钮边框；主要识别仍靠形状、文本与焦点环 |
| 主强调 IKB | `--accent` | `#002fa7` | `#8daeff` | 链接、轮廓章字/边、focus、选中、`SSS/SSS+` 实底；**不**用于大片装饰底 |
| 深强调 | `--accent-deep` | `#002477` | `#b9ccff` | 链接 hover、calc 文案强调 |
| 洗蓝 | `--accent-wash` | `#dfe7f4` | `#142b4d` | 验算纸底；例句/按钮 hover 浅洗；选中软态 |
| 蓝色软染 | `--accent-soft` | `rgba(0,47,167,.12)` | `rgba(112,151,255,.16)` | 按压/选中、悬停叠加 |
| 纸面主按钮 | `--button` / `--button-hover` | `#002fa7` / `#0a1f3d` | `#2c56dc` / `#416bea` | 仅任务区「发送」；暗色 hover 对比 4.65 刚好过 AA，若允许微调可用 `#3d62dc`（5.28） |
| 奶油主按钮 | `--cream` / `--cream-hover` / `--cream-ink` | `#f6e7c8` / `#ffefd1` / `#0a1f3d` | 同亮色 | 仅导航「新对话」的实心主按钮；暗色仍是同一奶油，不做反色 |
| 深蓝底文字 | `--rail-text` / `--rail-muted` | `#f4f1e7` / `#b4c2d6` | `#f4f1e7` / `#b1c1d8` | 导航 brand、状态卡值/标签；次级导航图标文字用 muted |
| 状态卡 | `--rail-card` / `--rail-card-border` | `rgba(255,255,255,.07)` / `rgba(255,255,255,.11)` | 同亮色 | 侧栏状态浮层卡；最终合成色亮 `#1b2f4b`、暗 `#151d29`。不用磨砂/模糊 |
| 深蓝底焦点/强调 | `--rail-accent` / `--rail-focus` | `#9fbcff` | `#9fbcff` | 导航 focus 环、代码标签、少量 rail 强调 |
| 深蓝语义状态 | `--rail-ok` / `--rail-warn` / `--rail-bad` | `#77dfbd` / `#ffd166` / `#ff9a86` | `#78dfbd` / `#f4cd76` / `#ff9a87` | 状态点、Debug Mock 徽标；不用于正文装饰 |
| 真代码墨底 | `--code-bg` / `--code-ink` / `--code-muted` / `--code-rule` | `#0a1f3d` / `#eff3fa` / `#9fb3d1` / `rgba(255,255,255,.14)` | `#030b18` / `#edf2fb` / `#9eb3d3` / `rgba(238,242,248,.10)` | 仅真实代码块；不是验算纸，不用于普通正文卡 |
| 成功/警告/错误 | `--ok` / `--warn` / `--bad` | `#0b7654` / `#8b5c00` / `#aa2a21` | `#72d7b3` / `#ecc36b` / `#ff9a8a` | 状态点、语义文字；不能用颜色替代文字/形状 |
| 错误浅底/深字/边 | `--bad-wash` / `--bad-deep` / `--bad-rule` | `#f8e6e1` / `#7f1c16` / `rgba(170,42,33,.42)` | `rgba(190,60,45,.2)` / `#ffd0c7` / `rgba(255,154,138,.45)` | 错误卡、未成功状态、危险轮廓；不把整条工具行刷红底 |
| 选区 | `--sel` | `#cfdcff` | `#244576` | `::selection` |

### 对比度约束（WCAG 2.x，按 token 实算）

- **硬门槛**：所有正常大小文字（含 12–13.5px 的脚注、标签、表头、错误正文、占位符）≥ **4.5:1**；大号文字 ≥3:1；焦点轮廓/关键图标 ≥3:1；暗色评级章实底/文字 ≥**8:1**（现有要求）；任何现有通过对的对比度不得下降。正文主题对照见下表（2026-12-29 用相对亮度公式计算；最终需以渲染后的 computed style 复测）。
- **透明叠层**：rail 状态卡是 7% 白叠在 `--rail-bg`（亮 `#0a1f3d` → 合成 `#1b2f4b`；暗 `#030c19` → `#151d29`）。不要把它放到更亮的背景上，否则 muted/状态色对比会下降。

| 前景 / 背景 | 亮色对比度 | 暗色对比度 |
| --- | --- | --- |
| `text` / `paper` | 14.55 | 15.74 |
| `text-2` / `paper` | 8.13 | 10.89 |
| `text-3` / `paper` | 5.25 | 7.92 |
| `text-3` / `surface` | 5.68 | 6.81 |
| `placeholder` / `surface` | 5.87 | 7.80 |
| `text-2` / `surface` | 8.80 | 13.55（`text` / surface） |
| `accent` / `paper` | 9.45 | 8.39 |
| `accent` / `surface` | 10.23 | 7.22 |
| `on-accent`（白） / `button` | 10.69（accent） | 6.05（`#2c56dc`） |
| `on-accent`（白） / `button-hover` | 16.45（`#0a1f3d`） | 4.65（`#416bea`，最小可接受；备选 `#3d62dc`=5.28） |
| 纸色 / `accent`（实底章文字，亮 paper；暗 `--paper`） | 9.45（paper `#f2f1ec`） | 8.39（paper `#071529`） |
| 奶油 `cream-ink` / `cream` | 13.46 | 13.46 |
| `cream-ink` / `cream-hover` | 14.51 | 14.51 |
| 奶油 / 深蓝（`cream` / `desk`） | 13.46 | 13.46 |
| `rail-text` / `rail-bg` | 14.56 | 17.36 |
| `rail-muted` / `rail-bg` | 9.11 | 10.73 |
| `rail-text` / 状态卡合成底 | 11.95 | 14.99 |
| `rail-muted` / 状态卡合成底 | 7.48 | 9.27 |
| `rail-focus` / 状态卡合成底 | 7.15 | 8.96 |
| `rail-ok` / `rail-warn` / `rail-bad` 在状态卡上 | 8.41 / 9.37 / 6.57 | 10.56 / 11.17 / 8.25 |
| `bad-deep` / `bad-wash` | 8.36 | 11.48（按合成底约 `#261f2c`；最终复测） |
| `bad` / `paper` | 6.06 | 8.92 |
| `ok` / `paper` | 4.97 | 10.53 |
| `warn` / `paper` | 5.12 | 10.96 |
| `code-ink` / `code-bg` | 14.79 | 17.55 |
| `code-muted` / `code-bg` | 7.71 | 9.24 |
| `rail-accent` / `code-bg`（代码标签） | 8.71 | ≥8.71 |
| calc `text` / `accent-wash` | 13.22 | 12.20 |
| calc `text-2` / `accent-wash` | 7.39 | 8.44 |

> 上表暗色 `text-2`/surface 一行只列了 `text`/surface；`text-2 #bcc9da` 对 `surface #10233f` 更高，不低于 4.5；最终仍以浏览器复测为准。

### 难度签与评级章颜色（真实数据专用）

难度色是**乐谱数据签名色**，不是主题强调色，不在首页、标题、示例、按钮、插画或装饰块上出现。只在 `td.has-diff` / 真实数据派生时渲染；明暗同色。

| 真实字段值 → class | 底色 `--diff-paper` | 文字色 | 边 | 文字对比度 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `BASIC` → `diff-basic` | `#6fd43d` | `#0a1f3d` | `rgba(10,31,61,.42)` | **8.74** | 不用白字（白字仅 1.88） |
| `ADVANCED` → `diff-advanced` | `#f8b709` | `#0a1f3d` | `rgba(10,31,61,.42)` | **9.22** | 高饱和黄底配墨蓝字 |
| `EXPERT` → `diff-expert` | `#ff818d` | `#0a1f3d` | `rgba(10,31,61,.42)` | **6.88** | 粉红底配墨蓝字 |
| `MASTER` → `diff-master` | `#9f51dc` | `#000000` | `rgba(10,31,61,.42)` | **4.68** | 白字只有 4.48 不达标；保留锁定紫底，用纯黑字过 AA |
| `Re:MASTER` → `diff-remaster` | `#ffffff` | `#0a1f3d` | `#b347d9` | **16.45** | 白底 + 紫边，与普通白纸区分 |

- 现有测试锁定了 `td.diff-basic{--diff-paper:#6fd43d; ...}` 等原始声明。**保留这些原有行原样**，把颜色用在新规则里（`background:var(--diff-paper); color:var(--diff-ink)`），另起 `td.diff-basic{--diff-ink:#0a1f3d}` 等规则；不要把原声明改写进同一条大规则。
- **评级章**：只由 `achievementRank()` 按既有 `RANK_FLOORS` 从真实达成率查表，JSON/API 返回的 `rank` 字符串不走此逻辑；只有 `SSS`、`SSS+` 有 `is-top` 实底 IKB，其余为 IKB 描边。不要按难度染成不同颜色，不要添加原文没有的“距下一档”文字或长度（本轮不改 JS 计算/文案）。章的形状与状态见 Components。
- **颜色预算**：实心 IKB 只允许出现在：`#send` 按钮（任务区主行动）、`SSS/SSS+` 评级章（最高荣誉，允许小实底）、必要的主链接下划线/文字、焦点环。`--btnNew` 用奶油；代码栏透明；railLabel 不用蓝；工具无底色；不要给表格整行、欢迎卡、头像、卡片边框刷 IKB 或洗蓝。难度五色只出现在真实标签，Mock 徽标仅调试常显。

## Typography

**总则：字体只用本机/系统栈（见 tokens），零外网字体请求。** 衬线只承担 `Milk`、回答正文、真实曲名（成绩表/卡片中的歌名）；界面标题、欢迎标题、按钮、输入、问题便签、设置、标签、脚注全部用无衬线；大数字/成绩/评级用 Bahnschrift/DIN 风数字族，只有真实代码才用等宽字体。

### 字号阶梯

| 角色 | 字体 token | 字重 | 字号 / 行高 / 字距 | 使用处 |
| --- | --- | --- | --- | --- |
| 品牌字标 | `--font-serif` | 700 | 38px/1/0.01em；平板 27px；手机 24px | 仅 `.brand h1` Milk |
| 欢迎标题 | `--font-sans` | 700 | 30px/1.35/0.005em；手机 24px/1.4 | `.heroLead`，一句自然的话，最多桌面一行/手机两行；不做 ad 排比 |
| 设置标题 | `--font-sans` | 700 | 24px/1.3/0.01em（手机 22px） | `#settings` 标题；不再用衬线 |
| 回答内标题 | `--font-sans` | 700 | h2 21px/1.45；h3 18px/1.4；h4 16px/1.4；手机各减约 1px | 回答中的小标题；不用衬线，不加大写英文眉题 |
| 回答正文 | `--font-serif` | 400 | 桌面 17.5px/1.88/0.01em；手机 16.5px/1.86/0.01em；强 700、斜体 400 italic | `.msg.bot .bubble`；正文舒适宽度 38em，不把短段落拉满 1040 |
| 曲名（成绩表） | `--font-serif` | 600 | 桌面 15.5px/1.5；手机 17px/1.4、700 | 真实 `data-col="song"` 的曲名；其他表格第一列仍 sans |
| 问题便签 | `--font-sans` | 500 | 15.5px/1.7/0；手机 15.5px/1.68 | `.msg.user .bubble`；不再是衬线大引用 |
| 欢迎副句 / 常规 UI | `--font-sans` | 400–500 | 14px/1.65–1.7；手机 13.5px/1.65 | `.heroSub`、设置说明、普通界面说明 |
| 示例标签 | `--font-sans` | 700 | 15px/1.4/0.01em | `.suggestion .label` |
| 示例描述 | `--font-sans` | 400 | 12.5px/1.5/0.01em | `.suggestion .desc`；真实信息不缩到 12px 以下 |
| 按钮 / 操作 | `--font-sans` | 700 | 13–14px/1.2/0.02em；导航主按钮 14px；次按钮 13px；手机 12.5–13px | 发送/停止/新对话/复制/重试等 |
| 导航标签 / 状态标签 | `--font-sans` | 600–700 | 12px/1.4/0.04–0.06em | `.railLabel`、状态 chip 标签、chip 值 13px/700 |
| 表头 | `--font-sans` | 700 | 12px/1.4/0.03em；颜色 `text-2` | `th`；不做全大写英文 |
| 表格正文 / 小指标 | `--font-sans` | 400–600 | 13.5px/1.6；手机小指标 12.5–13.5px | 通用单元格；曲名/数值单独处理 |
| 大数字 / 成绩 | `--font-numeric` | 700 | 桌面单曲 Rating 18px/1.15；手机单曲 Rating 26px/1.05；桌面达成率 15px/1.2；手机达成率 18px/1.2；定数 14px/1.2（手机 13.5px） | `--font-numeric`，`font-variant-numeric:tabular-nums lining-nums; font-feature-settings:"tnum" 1,"lnum" 1;` |
| 评级章 | `--font-numeric` | 700 | 12px/1/0.045em；最小不得小于 12px | `.rankStamp`；不随视口缩到 11px |
| 元信息 / 时间 / 耗时 | `--font-sans` 或 `--font-numeric` 数字部分 | 500 | 12–12.5px/1.5；颜色 `text-3`；数字 tabular | meta、finishHint、耗时、字数；保持可读，不抢正文 |
| 脚注 / 工具轨迹 | `--font-sans` | 500–600 | 12.5px/1.6（失败原因 12.5px/1.65） | `.tools/.tool/.toolReason`；非胶囊，不用 mono 全大写 |
| 代码 / 行内代码 | `--font-mono` | 400/500 | 代码块 13.5px/1.75；手机 12.5px/1.8；行内 0.84em | 仅真代码与行内代码；验算纸用 sans，不用代码字体 |
| calc 验算纸 | `--font-sans` | 500 | 14px/1.75；手机 13.5px/1.75；tabular-nums | 浅洗蓝纸片上的算式/代入，不是代码编辑器 |
| 输入 textarea | `--font-sans` | 400 | 16px/1.7（手机正好 16px，避免 iOS 自动放大） | 不再是 17px serif |
| 提示 / kbd / 脚注 | `--font-sans` | 500 | 12px/1.5 | `.hintKeys` 与 `.foot`、charCount；12px 是信息下限 |

### 排版规则

- **中文先行**：正文使用自然中文标点，行高足够；除小标签（≤0.06em）外不做明显字距；标题不要负字距或全大写。
- **段落宽度**：回答里的段落、列表、引用、标题等纯文字块最大宽度 `38em`（约 665px）；成绩表、真代码、验算纸可以占满 `780px`。短答案不要被拉成一整条 1000px 的长行。
- **数字工艺**：所有数据列与评级章使用 `font-variant-numeric: tabular-nums lining-nums`；大数字用 `--font-numeric`，保证 Bahnschrift/DIN 不可用时能落到系统 condensed/Arial Narrow/system sans，而不回退到衬线或等宽代码体造成错位。字重至少 700；不要用 `font-weight:800/900` 挤压中文字形。
- **大小写与标签**：工具状态、按钮、提示全部中文优先，不做装饰性英文全大写；代码语言名保持原始小写/大小写，按文件实际。
- **最小信息字号**：任何承载真实信息的文字（含时间、脚注、表头、标签、错误原因、占位说明）≥12px；需要更小视觉时用颜色/字重降级，不把字缩到 11px。装饰性文字已经全部删除。
- **响应式**：字号用固定 px 阶梯（欢迎标题 30→24、回答正文 17.5→16.5、曲名在手机升至 17 反超桌面 15.5 是因手机表格成为主视图），不随视口无限缩放；手机 textarea 16px、示例 desc 12.5px 不降。

## Layout

### 壳与几何

- **桌面（>1200px）**：`body` 为深蓝桌垫；`header.topbar` 固定左侧栏，宽 `--rail-w: clamp(272px,21vw,300px)`，透明/深蓝底，内边距 `28px 22px 22px`；`main` 是深蓝桌垫上的大圆角纸页，**外边距 `12px 12px 12px 0`**，高度 `calc(100dvh - 24px)`，`border-radius: var(--radius-page)`（26px），背景 `--paper`，`overflow:hidden`，`box-shadow: var(--shadow-page)`。**主区域禁止竖账线/网格背景**。≤1200px 的壳层回退见 Responsive Behavior（浏览器默认桌面基线检查在 1440×900 执行）。
- **页面顶部没有标题栏**：删除 `.deskHead`；纸页内 `.welcome` 从日志顶部直接开始，对话状态下 `.msg` 从日志顶部开始。
- **桌面内容栏**：`--content-max:1040px`，`--page-pad: clamp(24px,3.4vw,48px)`。`#log` 内宽会在 1440×900 下约 `1032px`（1440 − 300 rail − 12 右侧桌面间隙 − 96 页面左右内边距）。欢迎卡、输入坞、foot 最大 1040px 并居中；消息列宽见下。
- **消息列**：`#messages{width:100%;max-width:1040px;margin:0 auto;}`；`.msg{max-width:824px;margin:0 auto;display:grid;grid-template-columns:32px minmax(0,1fr);column-gap:12px;}`；`.avatar` 32px，答案 `.body{max-width:780px;width:100%}`。因此 1440 宽下：32 + 12 + 780 = 824px 的消息列在内容区居中，成绩表占满 body 的 **780px**（目标 760–780），左侧不再是旧版 508px 窄表 + 大片右空。欢迎/输入坞仍使用完整 1040 内容宽，形成“外宽内精”的节奏。
- **纸页层次**：`#log` 是纸页里唯一滚动区（`flex:1; min-height:0; overflow-y:auto`）；`composer` 是纸页底部非滚动的浮动输入坞区域，`background: transparent`，不再用一条横跨纸面的 2px 顶边线（只保留浮起输入卡本身的阴影）。
- **侧栏状态卡**：`.statusDock` 变成一张柔和深蓝浮层卡：`background:var(--rail-card)`（7% 白）、`border:1px solid var(--rail-card-border)`、`border-radius:16px`、`padding:12px 14px 8px`、`margin-top:26px`。内部 `.railLabel` 改为 `--rail-muted` sans 12/600、不做强调色；状态按 `--rail-hair` 发丝线分隔，每行 44px。**不用 backdrop-filter / 玻璃模糊**。
- **导航底部按钮**：`.actions` 放到底部（`margin-top:auto`），`display:grid;grid-template-columns:1fr 1fr;gap:8px;padding-top:22px`。`#btnNew` 跨两列（`grid-column:1/-1`），高 48px、奶油实心、墨蓝字；`#btnTheme` 与 `#btnSettings` 为两枚等宽次级按钮（高 44px、低透明度白底、浅色文字、圆角 14）。不再保留旧版横线 + 整行 ghost 的厚重菜单感。
- **桌面 1440×900 目标**：纸页 `1128×876`（左侧 300 rail；右边/上下 12 间隙），内容内宽约 1032；消息列 824 居中；body 780；table 780；欢迎/输入坞 ≤1040；无横向溢出。
- **间距标尺**：4（图标内距）/8（行间、按钮 gapless 分隔）/12（控件内小间隔、页面间隙）/16（卡片内距）/24（分区、面板内距）/32（大区块）/40–48（桌面纸页边距）；手机页面边距 18px、纸页间隙 8px。不要引入 13、18、22、28 等一套新的随意间距；圆角有专属 token，不受间距标尺限制。

### 壳层参考 CSS（桌面基线）

```css
*,*::before,*::after{box-sizing:border-box}
html,body{height:100%}
body{
  margin:0; display:grid; grid-template-columns:var(--rail-w) minmax(0,1fr);
  height:100dvh; overflow:hidden; background:var(--desk); color:var(--text);
  font-family:var(--font-sans); font-size:15px; line-height:1.65;
}
header.topbar{
  display:flex; flex-direction:column; min-width:0; min-height:0;
  padding:28px 22px 22px; overflow-y:auto; background:var(--rail-bg); color:var(--rail-text);
}
.brand{padding:4px 4px 0}
.brand h1{
  margin:0; color:var(--rail-text); font-family:var(--font-serif);
  font-size:38px; font-weight:700; line-height:1; letter-spacing:.01em;
}
.statusDock{
  display:flex; flex-direction:column; min-width:0; margin-top:26px;
  padding:12px 14px 8px; background:var(--rail-card);
  border:1px solid var(--rail-card-border); border-radius:var(--radius-card);
}
.railLabel{
  color:var(--rail-muted); font-family:var(--font-sans); font-size:12px;
  font-weight:600; line-height:1.4; letter-spacing:.06em; padding-bottom:6px;
}
.statusBar{display:flex; flex-direction:column; min-width:0}
.statusBar .chip, .regionChip{
  min-height:44px; display:flex; align-items:center; gap:8px;
  color:var(--rail-text); border-bottom:1px solid var(--rail-hair); min-width:0;
}
.statusBar .chip:last-child{border-bottom:0}
.statusBar .chip span{color:var(--rail-muted); font-size:12px; font-weight:600}
.statusBar .chip b{font-size:13px; font-weight:700; overflow:hidden; text-overflow:ellipsis; white-space:nowrap}
.regionChip{color:var(--rail-muted); font-size:12px; font-weight:600; gap:8px}
.regionChip select{min-height:44px; color:var(--rail-text); background:transparent; border:0; font:600 13px var(--font-sans);}
.actions{display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:auto; padding-top:22px; flex:0 0 auto}
.actions button{
  min-height:44px; border-radius:var(--radius-control); font-family:var(--font-sans);
  font-weight:700; cursor:pointer; transition:background-color var(--dur-fast) var(--ease), color var(--dur-fast) var(--ease);
}
#btnNew{
  grid-column:1/-1; min-height:48px; padding:0 16px 0 18px;
  display:flex; align-items:center; justify-content:space-between;
  background:var(--cream); color:var(--cream-ink); border:0; font-size:14px;
  box-shadow:0 8px 18px -12px rgba(0,0,0,.5);
}
#btnNew:hover{background:var(--cream-hover)}
#btnNew:active{transform:translateY(1px)}
#btnTheme,#btnSettings{
  display:inline-flex; align-items:center; justify-content:center; gap:6px; padding:0 8px;
  background:rgba(255,255,255,.045); color:var(--rail-muted);
  border:1px solid var(--rail-card-border); font-size:13px; font-weight:600;
}
#btnTheme:hover,#btnSettings:hover{background:var(--rail-hover); color:var(--rail-text)}
#chipMock{background:var(--rail-warn); color:#211900; border:0; border-radius:6px; min-height:22px; padding:0 6px; align-self:center; font-size:12px; font-weight:700}
#chipMock::before{display:none}

main{
  position:relative; display:flex; flex-direction:column; min-width:0; min-height:0;
  margin:var(--page-gap) var(--page-gap) var(--page-gap) 0;
  height:calc(100dvh - 2 * var(--page-gap));
  background:var(--paper); border-radius:var(--radius-page);
  box-shadow:var(--shadow-page); overflow:hidden;
}
#log{
  flex:1 1 auto; min-height:0; overflow-y:auto; overscroll-behavior:contain;
  padding:0 var(--page-pad) 12px; scrollbar-width:thin;
  scrollbar-color:var(--rule-strong) transparent;
}
#messages{width:100%; max-width:var(--content-max); margin:0 auto}
```

> 状态行既有 DOM 中的 `.chip` 类名、id、`.statusDock.expanded` / `.mock-on` 逻辑保持不变；以上新样式若与旧响应式优先级冲突，builder 要在最终层叠中覆盖并将源码旧几何声明清理掉（不要简单追加后又让旧规则生效）。

## Elevation & Depth

使用“纸放在桌上”的 3 级层次，而不是到处浮起的卡片：

| 层级 | 对象 | 做法 |
| --- | --- | --- |
| L0 桌垫 | `body` / `header.topbar` | 纯深海军蓝（暗色 `#030c19`）；无阴影、无渐变、无噪点纹理 |
| L1 纸页 | `main` | 暖纸页 + 26px 圆角 + `--shadow-page`；暗色用 1px 微亮内沿 `0 0 0 1px rgba(238,242,248,.06)` 与桌垫区分；**没有竖线/网格/背景图** |
| L2 纸面组件 | 状态卡、欢迎例句条、提问便签、成绩表、设置面板 | 靠纸面色差（`surface` vs `paper`/`paper-2`）、1px 边框、少量圆角分层。状态卡在深蓝上是白色 7% 叠层 + 边框。表格/例句不加重阴影。 |
| L2.5 浮起操作 | 输入坞、设置面板、toBottom、toast | 仅这些允许明显阴影：输入坞 `--shadow-dock`，设置 `--panel-shadow`，toBottom `--float-shadow`，toast `--panel-shadow` 级别；发光/彩色光晕禁止。 |
| 深墨嵌入 | 真代码块 | 比纸面更深的墨蓝 `--code-bg`，用边界与亮度下沉表示“这是代码”，不是升起；暗色更下沉到 `#030b18`。验算纸是浅洗蓝纸片，不是深墨嵌入。 |

- 暗色主题中，surface 必须比 paper 略亮：`#10233f` > `#071529` > `#030c19`；亮色主题中 surface 比 paper 略亮：`#fbfaf5` > `#f2f1ec` > desk navy。
- 不要用 `backdrop-filter`、大面积内阴影/外发光、霓虹 box-shadow、渐变边框、3D 倾斜；按钮/示例条的 `translateY(1px)` 按压是唯一的位移反馈（消息进入的 4px 上移另见 Motion）。
- z-index 沿用现有层：`toBottom` 在纸页内容之上但不遮挡输入文字；`settingsScrim/settings` 覆盖全页且背景 inert；`toast` 高于 modal（保留现有 60 约定）。不要为了阴影增加超出既有的 stacking context。

## Shapes

**圆角家族**：纸页与输入坞最大（柔和、纸边），内部卡片中等，控件较小，标签紧致；不做“所有元素统一圆角”或满屏胶囊。

| Token | 值 | 用途 |
| --- | --- | --- |
| `--radius-page` | 26px（手机 24px） | `main` 纸页四角；平板/手机保留 24px 上圆角/整体圆角 |
| `--radius-dock` | 26px | `.inputWrap` 浮起输入卡；外层 `.composer` 不加圆角 |
| `--radius-card` | 16px | 侧栏状态卡、成绩表外框、手机账行卡、设置面板内部小卡（或 24 面板本身） |
| `--radius-control` | 14px | 按钮、示例条、问题便签（可左上 4px 便签角变体）、toBottom、toast |
| `--radius-field` | 12px | 设置里的口令输入、关闭按钮、工具内小按钮、switch 轨道容器等小控件 |
| `--radius-code` | 18px | 真代码块（calc 16px） |
| `--radius-tag` | 6px | 难度彩色签、Mock 小标签、小状态徽标 |
| `--radius-stamp` | 5px | 评级章（边框 1.5px + 微旋转，不是圆章） |
| `--radius-switch` | 999px | 仅开关轨道/圆形滑块和状态小圆点；**不要**给按钮、通用卡片用胶囊 |

- **问题便签**：`border-radius: 4px 16px 16px 16px`（左上收紧像从便签本撕下），是唯一非对称形状；不要每张 card 都做斜角。
- **评级章**：矩形小印章 `border-radius:5px`，固定 `transform: rotate(-2deg)`；不随机旋转、不做圆形徽章、不改变文本顺序。放在表格/手机卡内部需要预留 1–2px 溢出空间（父级不要 `overflow:hidden` 裁掉旋转角；表格外层如需裁切用足够 padding，不裁章）。
- **头像/角色标记**：桌面保留 `.avatar`，32×32、圆角 10px 的小纸标；手机可隐藏（见 Responsive）。
- **图标**：沿用内联 SVG（加号、主题、设置、复制等），线宽与人眼比例不变，描边圆头；不用 emoji、图标字体、外部图标库。状态点可为 6px 圆点；工具进行中用 6px 空心环，不用菱形小粘贴。
- **发丝线**：1px 直线足够；不使用双线、虚线装饰、波浪边、胶带贴纸或撕纸 PNG。

## Components

**通用状态约定**：`:hover` 与位移只给真正的交互元素（`button`、`a[href]`、`label`、`input`、`select`、`textarea`、可聚焦的 `[tabindex]`）；非交互的 `tr`、`.tool`（实际是 `<span>`）、`.toolItem` 不显示手形、不响应 hover、不做可按压错觉。所有按钮/链接/输入/select/switch/重试/复制/关闭的可点击区域 ≥44×44 CSS px；禁用用原生 `disabled`，同时有颜色/形态变化，不只依赖透明度。`:focus-visible` 不得被 `overflow:hidden` 裁掉或去掉圆角；小程序按钮内图标 `aria-hidden`，文本标签保留。

### 1. App Shell · 顶栏/侧栏导航/状态卡

- **结构不改**：`header.topbar` 内依次 `.brand`、`#statusDock`、`.actions`；DOM 角色、id、ARIA 全部保留。品牌只保留精确的 `<div class="brand">\n    <h1>Milk</h1>\n  </div>`，不加副标题、眉题、图形、徽标、点/圆环。`.brand h1` 用 `--font-serif` 700、暖白 `--rail-text`。
- **状态卡**：`.statusDock` 是侧栏里的柔和浮层（亮/暗模式都用 rgba 白 7%），圆角 16px、内边距 `12px 14px 8px`、细边 `--rail-card-border`；`.railLabel` 降为 `--rail-muted`、12px/600、字距 .06em，不再用蓝色。状态行 `.chip` 沿用 `.dot`，颜色只由 `.ok/.warn/.bad` 状态决定，加文字值；状态标签 muted、值 `--rail-text` 13px/700；行间用 `--rail-hair`。不要彩色胶囊，不要大圆点；圆点 6px，作为状态辅助（文字是主证据）。`#chipMock` 是 Debug 例外：`--rail-warn` 琥珀底、`#211900` 字、半径 6px、12px/700，显示完整「Mock 演示」；手机折叠态也必须完整可见（可与模型位互换，不裁字）。
- **区服**：`.regionChip` 保留 `select#selRegion` 五选项与原 JS；44px 高、透明背景、文字 `--rail-text`、外框/下划线弱化。focus 用 `--rail-focus` 2px 环。
- **导航按钮层**：`#btnNew` 奶油实心（`--cream` / `--cream-ink`，48px 高、宽占满侧栏、radius14、sans14/700；`justify-content:space-between` 文案左、＋号右，图标 16px）。`#btnTheme`、`#btnSettings` 是次一级：并排两列、44px 高、透明低白底 `rgba(255,255,255,.045)`、1px `--rail-card-border`、radius14、`--rail-muted` 字、13px/600，图标 16px；不抢奶油主按钮。不要给它们 IKB 或奶油底。
- **图标**：沿用现有三个内联 SVG（加号、月亮/太阳切换、设置滑杆）；不引入 emoji/外链。SVG 一律 `flex:0 0 auto; stroke-width:1.8` 左右与既有路径一致，颜色 `currentColor`。主题切换只改变 `data-theme` 和图标可见性，不做旋转 360° 表演（最多 140ms 淡入）。

| 按钮 | Default | Hover（`hover:hover`） | Active/Pressed | Focus-visible | Disabled / Hidden |
| --- | --- | --- | --- | --- | --- |
| `#btnNew` 新对话 | cream 底 ink 字，细阴影 | `--cream-hover`，无位移 | `translateY(1px)`，阴影减弱 | `outline:2px solid var(--rail-focus); outline-offset:3px` | 不适用；始终可触发原生 confirm |
| `#btnTheme/#btnSettings` | 低白底、muted 字、边框 `--rail-card-border` | 背景 `--rail-hover`，文字 `--rail-text` | `translateY(1px)`，背景 `--rail-card-hover` | 同上 rail-focus 环 | 无禁用态；设置打开时 `aria-expanded=true` 保持浅亮底与 rail-text |
| `.statusToggle`（手机） | 透明、muted 图标、左发丝线、44×44 | 背景 `--rail-hover`，文字 rail-text | 同 hover 按压 | rail-focus 环内缩 2px 以免裁切 | 桌面隐藏；展开时图标 `rotate(180deg)` 140ms |

> 现有链接/按钮的通用 focus 环仍要保留：纸页上用 `--focus`，深蓝 rail 上用 `--rail-focus`。全局移除了 `border-radius:0` 的旧规则，控件焦点环随控件圆角走。

### 2. 按钮、链接与操作状态矩阵

所有按钮统一 `font-family:var(--font-sans); font-weight:700; cursor:pointer; border:0;`、`transition: background-color var(--dur-fast) var(--ease), color ..., border-color ..., transform var(--dur-fast) var(--ease), box-shadow ...`。按压位移最多 1px。

| 控件（选择器） | Default | Hover | Active | Focus-visible | Disabled / 特殊 |
| --- | --- | --- | --- | --- | --- |
| 发送 `#send` | 44px 高，`padding:0 18px`，IKB `--button` 底、`--on-accent` 白字，sans13/700，radius14，箭头 15px stroke2 | 亮 `#0a1f3d`；暗 `--button-hover`（白字对比 4.65，可换 `#3d62dc`），边框同步 | `translateY(1px)` | `outline:2px solid var(--focus); outline-offset:3px`；与 `inputWrap:focus-within` 不叠加成杂乱多重环 | `#send:disabled`：`--paper-2` 底、1px `--rule` 边、`--text-3` 字，`cursor:not-allowed`，无阴影；空输入/请求中/file 模式 |
| 停止 `#stop` | 仅请求中可见；44px 高，透明底、1px `--bad-rule` 边、`--bad-deep` 字（文）+ `--bad` 图标，radius14 | `--bad-wash` 底，保持 `--bad-deep` 字 | 同发送按压 | 纸面 `--focus` 环 | 隐藏用 `hidden`，不占位；不与发送同时显示 |
| 清空 `#clearInput` | 仅输入非空且可输入时显示；44×44，透明、`--text-3` 的 16px × 图标，radius12 | `--accent-wash` 底、`--accent` 图标 | 轻微下压 | `--focus` 环 | 不存在 disabled；请求中隐藏时保留输入内容，不清空 |
| 代码复制 `.codeCopy` | 深蓝代码栏内 min-width52、min-height44，透明底、1px `--code-rule` 边、`--code-ink` 字，radius10 | 背景 `rgba(255,255,255,.08)`，文字/边框仍保持高对比 | `translateY(1px)` | `outline-color:var(--rail-focus)`；环偏移 2px | 永远显示在真代码栏；点击 toast「已复制代码」 |
| 验算复制 `.code.calc .codeCopy` | 透明底、`--rule-strong` 边、`--accent-deep` 字 | `--button` 底、白字、边框 `--button`（亮 10.69；暗 `#2c56dc` 6.05） | 轻微下压 | 纸面 `--focus` 环 | 同上；不把验算纸变深色 |
| 回答复制 `.meta .act`（复制） | `min-width:44px;min-height:44px;padding:0 8px`，透明底、`--text-2` 字，12.5px/600，sans，不再下划线 | `--accent` 字，透明底 | 轻微下压 | `--focus` 环 | 只在有答案且收尾后由 JS 显示；不伪造内容 |
| 部分完成重试 `.act.retryWhole` | min-height44、padding 0 12、透明底、1px `--bad-rule` 边、`--bad-deep` 字，radius12 | `--bad-wash` 底、`--bad-deep` 字 | 轻微下压 | `--focus` 环 | 仅 partial 且 retryable 时显示；complete 不显示 |
| 错误重试 `.retry` / 错误内按钮 | `min-height:44px;padding:0 14px;` 透明/纸面底、1px `--bad` 或 `--bad-rule` 边、`--bad-deep` 字，radius12，sans12.5/600 | 实底 `--bad` + 反色字（亮 hover 用 `--surface` 字，实际对比须验收 ≥4.5；未达则维持透明底 + `--bad-deep` 字），边框同步 | 轻微下压 | `--focus` 环 | 按错误类型由 JS 决定是否显示；无权限/不可重试不显示重试 |
| 关闭设置 `#btnCloseSettings` | min-width56、min-height44、透明底、1px `--rule-strong` 边、`--text-2` 字，radius12 | `--accent-wash` 底、`--text` 字、边框 `--rule-strong` | 轻微下压 | `--focus` 环 | 无禁用态 |
| 例句条 `.suggestions button` | 见 §5；radius14，`min-height:56px`，surface；label+desc，无编号/箭头 | `--accent-wash` 底，边框 `--accent-soft`，label 仍主墨 | `--accent-soft` 底，`translateY(1px)` | `outline:2px solid var(--focus); outline-offset:2px` | `:disabled` 仅 file 模式：`opacity:.48;cursor:not-allowed;background:var(--surface)`；不显示 hover |
| 回到底部 `#toBottom` | `hidden` 默认；min-height44、padding 0 14、`--surface` 底、1px `--accent` 边、`--accent-deep` 字，sans12.5/600，radius14，`--float-shadow` | 亮 `--button` 底白字；暗 `--button`(#2c56dc) 白字，边框同步 | `translateY(1px)` | 纸面 `--focus` 环 | 由 `setJumpButton` 显示；不得盖住输入坞或正文：预留在 `.composer.has-jump` 的 48px 带内 |
| 链接 `.bubble a`、`.fileModeCard a` | `--accent` 字、下划线 1px、offset 4px；`text-underline-thickness` 1px | `--accent-deep`，下划线 2px | 同 hover | `--focus` 环 | 不把链接变成按钮；下划线是识别，不要只靠颜色 |

**焦点与键盘**：`:focus-visible{outline:2px solid var(--focus);outline-offset:3px}`；在深色代码块/侧栏内按上文切 `--rail-focus`。`outline-offset` 必须让 44px 控件在容器内完整可见；`#input` 的焦点由 `.inputWrap:focus-within` 表现（见 §8），不再给 textarea 画第二圈。`Esc`、Tab 顺序、inert 和焦点归还全部由现有 JS 负责，视觉改造不得改变。

### 3. 设置面板与主题开关

- **真实模态**：`#settingsScrim` + `#settings[role=dialog][aria-modal=true]` 可沿用原显示切换与焦点陷阱。右侧/上方滑入的纸面板：`top:18px; right:18px; width:min(448px, calc(100vw - 32px)); max-height:calc(100dvh - 36px); overflow:auto; background:var(--surface); border:1px solid var(--rule-strong); border-radius:var(--radius-card); box-shadow:var(--panel-shadow); padding:0;`。遮罩：亮 `rgba(4,14,32,.48)`，暗 `rgba(0,0,0,.64)`，不加 blur。
- 内层 `.settingsInner{padding:24px 24px 26px}`。`.settingsHead{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding-bottom:16px;border-bottom:1px solid var(--rule)}`。`.settingsHead .title{margin:0;font:700 24px/1.3 var(--font-sans);letter-spacing:.01em;color:var(--text)}`；里面的 `<span>`（口令与离线调试）改为 block/inline 小标：`font:500 12.5px/1.6 var(--font-sans);color:var(--text-3);letter-spacing:.01em;margin-top:4px`。**标题不再用 serif。**
- `.field label{display:block;margin:0 0 6px;color:var(--text-2);font:500 13px/1.65 var(--font-sans)}`；`#tokenInput{width:100%;min-height:44px;padding:0 12px;border:1px solid var(--rule-strong);border-radius:var(--radius-field);background:var(--paper);color:var(--text);font:500 13px/1.5 var(--font-mono);letter-spacing:.02em}`；placeholder `--placeholder` 500；focus `outline:none; border-color:var(--accent); box-shadow:0 0 0 3px var(--focus-halo)`。输入值不被遮挡、不加眼睛切换按钮（不做范围外功能）。
- `.settingsGrid` 保留两栏（窄屏一栏）；`.settingsSide` 行距 24px。`.check{display:inline-flex;align-items:center;gap:10px;min-height:44px;color:var(--text);font:600 13.5px/1.5 var(--font-sans);cursor:pointer}`。复选框本体改成 44×26 的开关轨道（switch 是唯一允许的胶囊形）：`appearance:none;position:relative;flex:0 0 auto;width:44px;height:26px;margin:0;border:1px solid var(--rule-strong);border-radius:999px;background:var(--paper-2);cursor:pointer;transition:background var(--dur-fast) var(--ease),border-color ...}`；`::after` 圆形滑块 18px，`top:3px;left:3px;background:var(--surface);box-shadow:0 1px 2px rgba(4,14,32,.25);transition:transform var(--dur-fast) var(--ease)`；`:checked{background:var(--button);border-color:var(--button)}`、`:checked::after{transform:translateX(18px);background:#fff}`；`:focus-visible{outline:2px solid var(--focus);outline-offset:3px}`。暗色选中轨道 `#2c56dc` 白滑块，可辨；关闭轨道用 `--paper-2` + 强边，不只靠颜色，滑块位置+ARS checked 语义齐全。
- `.settings .note{margin:12px 0 0;color:var(--text-2);font:400 12.8px/1.78 var(--font-sans);letter-spacing:.01em}`；设置内提示是一段可信说明，保留全部原文。面板外错误不自动弹设置；只有用户点「填写访问口令」或原生设置按钮才打开。
- 主题：`html[data-theme="dark"]` 只换 tokens；初始亮色、`miruku.theme` 持久化、`meta[name=theme-color]` 亮 `#f2f1ec`/暗 `#071529` 不变；主题按钮 `icoMoon/icoSun` 显隐不变。主题切换本身不重播页面入场动画、不重载列表。
- **主题三态**：亮（纸页暖、桌垫深蓝）、暗（纸页墨蓝 `#071529`、卡片 `#10233f`、桌垫 `#030c19`）、`prefers-color-scheme` 不自动覆盖用户已选主题（保持原 JS 行为，默认亮）。暗色下奶油 New、IKB 章、难度五色保持同样语义；不要简单 `filter: invert()`。

### 4. 空状态 / 欢迎工作台（Home & Empty State）

**文案（P0 实现采用）**

- `.heroLead`：**“查定数、算 Rating、找练习曲、看情报。”**（按用户反馈回滚的原始主标题；不使用“想算分，还是想练琴？”）
- `.heroSub`：**“把曲名、定数或现在的 Rating 告诉我。”**（不解释产品、不吹本地计算；信任句只在底部出现一次。）
- 分区名 `.sugTitle`：**“可以这样问”**，sans 13px/700、`--text-2`；**删除**前面的 7px 蓝方块，**删除** `.sugMeta`，**删除** 01–05，**删除**箭头。
- 5 条真实按钮的 `data-q`、`.label`、`.desc` 文本**逐字保留**（见 Preserved Contracts）：
  1. 查谱面 — 例 · 系ぎて MASTER · 定数 / 物量 / 上线日
  2. 定数反查 — 例 · 定数 14.9 的曲子有哪些
  3. 推分建议 — 例 · Rating 14000 → 15000，按当前水平分三档推荐
  4. 算 Rating — 例 · 定数 13.7 · SSS · 达成率 100.3%
  5. 理论上限 — 例 · 舞萌 DX 目前的理论最高 Rating

**桌面样式**

```css
.welcome{min-height:100%;display:flex;align-items:center;padding:24px 0 28px}
.welcomeCard{width:100%;max-width:var(--content-max);margin:0 auto;text-align:left}
.welcomeIntro{max-width:780px;padding-bottom:16px;border-bottom:1px solid var(--rule)}
.heroLead{margin:0 0 4px;color:var(--text);font-family:var(--font-sans);font-size:30px;font-weight:700;line-height:1.35;letter-spacing:.005em;text-wrap:balance}
.heroSub{margin:0;color:var(--text-2);font-family:var(--font-sans);font-size:14px;font-weight:400;line-height:1.7;letter-spacing:.01em;text-wrap:pretty}
.suggestionHead{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:16px 0 8px}
.sugTitle{display:block;color:var(--text-2);font-family:var(--font-sans);font-size:13px;font-weight:700;line-height:1.5;letter-spacing:.04em}
.sugTitle::before,.sugMeta,.sugNo,.sugArrow{display:none !important}
.suggestions{display:flex;flex-direction:column;gap:8px;border:0;text-align:left}
.suggestions button{
  display:flex;align-items:center;gap:14px;width:100%;min-height:56px;margin:0;padding:8px 16px;
  border:1px solid var(--rule);border-radius:var(--radius-control);background:var(--surface);color:var(--text);
  font-family:var(--font-sans);font-weight:400;text-align:left;cursor:pointer;
  box-shadow:var(--shadow-note);
  transition:background-color var(--dur-fast) var(--ease),border-color ...,transform var(--dur-fast) ...
}
.sugText{display:flex;flex:1 1 auto;align-items:baseline;gap:16px;min-width:0}
.sugText .label{flex:0 0 92px;color:var(--text);font-family:var(--font-sans);font-size:15px;font-weight:700;line-height:1.4;letter-spacing:.01em;white-space:nowrap}
.sugText .desc{min-width:0;color:var(--text-2);font-family:var(--font-sans);font-size:12.5px;font-weight:400;line-height:1.5;letter-spacing:.01em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media (hover:hover){
  .suggestions button:hover{background:var(--accent-wash);border-color:var(--accent-soft)}
  .suggestions button:hover .label, .suggestions button:hover .desc{color:var(--text)}
}
.suggestions button:active{background:var(--accent-soft);transform:translateY(1px)}
.suggestions button:disabled{cursor:not-allowed;opacity:.48;background:var(--surface);transform:none}
```

**手机样式（≤720px）**见 §Responsive，五条保持 `display:flex`、`min-height:56px`、`gap:6px`；`.desc` 允许换行（`white-space:normal;overflow:visible`），不截断真实例句。点击只填入草稿，不发送。

**打开时状态**：无对话记录且非 file 模式显示欢迎；file 模式显示引导卡并隐藏欢迎（现有 JS）。页面已加载完成，不加入场编排。示例按钮 `title` 可设原 `data-q` 供鼠标预览，但不要增加可见说明句。

### 5. 消息、提问便签与回答排版

- **问题便签**（`.msg.user`）：短、安静、可编辑前可读；使用 sans 15.5px/1.7、500，`--surface` 底（暗色 `#10233f`，与墨蓝纸面有层次），1px `--rule` 边，`border-radius:4px 16px 16px 16px`，`padding:10px 14px`，`box-shadow:var(--shadow-note)`。`max-width:min(100%, 36em)`；文字保留 `white-space:pre-wrap` 处理多行提问。**不再**用 serif16/600、不再发蓝边、不再有 `Question / 问`。长问题自然换行，超过 4000 的输入已由 maxlength 阻止。
- **回答**（`.msg.bot`）：serif 17.5px/1.88（手机16.5/1.86）、400、`--text`；`.body` 宽 100%、最大 780px，使真实表格占满 780；而所有纯文字块最大 `38em`。`.bubble` 无背景无边框无内边距（不是聊天气泡），只有纸面正文。`a` 带下划线；`strong` 700；`b` 主墨；`ul` marker 用 `--accent`；`blockquote` 用 1px `--rule`、`--accent-wash` 浅洗底、`--text-2`、`border-radius:10px;padding:10px 14px`；`hr` 1px `--rule-strong`。
- **进入动效**：见 Motion：整体上移 4px + opacity 0→1，220ms；不给每条内部元素排队入场。reduced-motion 时直接出现。
- **头像/角色**：桌面 `.avatar` 32×32、radius10、sans 12.5px/700（不再是衬线），user：`--accent-wash` 底 + `--accent-deep` 字；bot：`--text` 底 + `--paper` 字（暗色墨色反转为浅底深字亦可，对比高）。`aria-hidden` 保留。手机隐藏头像释放宽度（见 Responsive），问题便签 vs 衬线正文已足够区分角色。

```css
#messages{width:100%;max-width:var(--content-max);margin:0 auto;padding:0 0 12px}
#messages:empty{display:none}
.msg{
  display:grid;grid-template-columns:32px minmax(0,1fr);column-gap:12px;align-items:start;
  width:100%;max-width:824px;margin:0 auto;padding:20px 0 18px;border-top:1px solid var(--rule);
}
.msg:first-child{border-top:0;padding-top:20px}
.avatar{display:grid;place-items:center;width:32px;height:32px;margin-top:2px;border-radius:10px;font-family:var(--font-sans);font-size:12.5px;font-weight:700;line-height:1;letter-spacing:0}
.msg.user .avatar{background:var(--accent-wash);color:var(--accent-deep);border:1px solid transparent}
.msg.bot .avatar{background:var(--text);color:var(--paper);border:0}
.body{min-width:0;width:100%;max-width:780px;display:flex;flex-direction:column;align-items:flex-start}
.body::before{content:none !important;display:none !important}
.msg.bot .body{margin-right:auto}
.msg.user .body{margin-left:0}
.bubble{
  min-width:0;max-width:100%;margin:0;padding:0;border:0;border-radius:0;background:transparent;box-shadow:none;
  color:var(--text);font-family:var(--font-serif);font-size:17.5px;font-weight:400;line-height:1.88;letter-spacing:.01em;
  white-space:normal;overflow-wrap:break-word;text-wrap:pretty;
}
.msg.user .bubble{
  align-self:flex-start;width:auto;max-width:min(100%,36em);padding:10px 14px;
  border:1px solid var(--rule);border-radius:4px 16px 16px 16px;background:var(--surface);
  color:var(--text);font-family:var(--font-sans);font-size:15.5px;font-weight:500;line-height:1.7;letter-spacing:0;
  white-space:pre-wrap;text-wrap:pretty;box-shadow:var(--shadow-note);
}
.msg.user .bubble > div{margin:0}
.bubble > div{margin:0 0 12px;max-width:var(--prose-max)}
.bubble > div:last-child{margin-bottom:0}
.bubble h2,.bubble h3,.bubble h4{margin:24px 0 9px;max-width:var(--prose-max);color:var(--text);font-family:var(--font-sans);font-weight:700;line-height:1.45;letter-spacing:.005em}
.bubble h2{font-size:21px}.bubble h3{font-size:18px}.bubble h4{font-size:16px}
.bubble h2:first-child,.bubble h3:first-child,.bubble h4:first-child{margin-top:0}
.bubble ul,.bubble ol{margin:10px 0 12px;max-width:var(--prose-max);padding-left:1.35em}
.bubble li{margin:5px 0;padding-left:2px}.bubble li::marker{color:var(--accent)}
.bubble blockquote{margin:16px 0;padding:10px 14px;max-width:var(--prose-max);border:1px solid var(--rule);border-radius:10px;background:var(--accent-wash);color:var(--text-2)}
.bubble a{color:var(--accent);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px}
.bubble a:hover{color:var(--accent-deep);text-decoration-thickness:2px}
.bubble hr{border:0;border-top:1px solid var(--rule-strong);margin:22px 0}
.bubble b{font-weight:700;color:var(--text)}.bubble i{font-style:italic}
.bubble code{padding:1px 5px 2px;border:0;border-radius:5px;background:var(--accent-wash);color:var(--text);font-family:var(--font-mono);font-size:.84em;font-weight:400;letter-spacing:0;white-space:normal;overflow-wrap:break-word;word-break:normal}
```

- **回答里的 `pre`**：只用于**真代码**，由 `codeBlock()` 包进 `.code`；裸 `pre` 也沿用深墨（`--code-bg`，`--code-ink`，radius 16，padding 14 17 17，mono13.5/1.75；overflow:auto 仅代码块内部横滚）。
- **错误标题/错误卡**即使出现在原始回答（`.bubble > .errTitle`）后，正文仍保留衬线；`.errTitle` 本身改用 sans 20px/700（见 §11）。回答中不要插入广告眉题、编号、报告封面、渐变、对话气泡尾巴等模板装饰。

### 6. 成绩表（桌面三线成绩纸 / 手机 grid 账行卡）

**呈现层 gating（不改计算、不改文本）**：在 `renderMarkdown` 的 `flushTable` 里保留所有既有锁定行（`diff`、`rank`、`tdClass`、`title`、`renderMarkdown(bot.raw)`），只追加 `data-col` 与 `data-ledger` 属性。

```js
// 放在 renderMarkdown 之前；只决定展示角色，不判断/计算成绩。
function columnKind(label, index){
  if (index === 0) return 'song';
  const s = String(label).replace(/\s+/g, ' ').trim();
  if (/^(单曲\s*Rating|单曲\s*评分|Single\s*Rating)$/i.test(s)) return 'score';
  if (/^(定数|谱面定数|Chart\s*Constant|DS)$/i.test(s)) return 'req';
  if (/^(难度|Difficulty)$/i.test(s)) return 'diff';
  if (/^(达成率|Achievement(?:\s*Rate)?)$/i.test(s)) return 'rate';
  return 'extra';
}
```

在 `flushTable` 中：

```js
const kinds = headers.map((c, i) => columnKind(c, i));
const isScoreLedger = kinds.includes('score') && kinds.includes('rate');
const head = headers.map((c, i) => `<th scope="col" data-col="${kinds[i]}">${inline(c)}</th>`).join('');
// …保留既有 body 映射与 diff / rank / tdClass / stamp 四行不变…
// 仅给既有 td 增加 data-col，并把 data-role 原样保留：
return `<td data-col="${kinds[i]}" data-role="${role}"${tdClass}><span class="cellLabel">${esc(label)}</span><span class="cellValue">${inline(c)}${stamp}</span></td>`;
// …最后：
out.push(`<table class="md"${isScoreLedger ? ' data-ledger="score"' : ''}><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`);
```

- **只呈现**：`kinds` 只读已有表头；`isScoreLedger` 要求同时存在真实 `单曲 Rating` 与 `达成率` 两列，才进入手机成绩账行布局。没有 `score`/`rate` 的普通表格、非成绩表、未知表头一律走“普通多列表格”：桌面保持通用三线纸表，手机保持“每行一张竖向 id/value 卡片”的回退（block/inline 流式，不排成假账行）。不得根据单元格数值猜别的列、补字段、修改任何 `c`/`text`/`label`/`stamp`、重写 `raw` 或生成额外行。
- 第一列始终 `song`（既有的 primary）；其余仅规范列名识别。`headers[i]` 缺失时仍按旧逻辑 `字段 N` 作 label，mobile fallback 不溢出。
- **不要移动/改写锁定字面量**：`RANK_FLOORS` 两行、`achievementRank` 上限 101、`difficultyClass`、四条 `td.diff-*` 与原 `.rankStamp.is-top` 规则、`const diff = ...`/`const rank = ...`/`const tdClass = ...`/`title="达成率 ${esc(text)} 对应评级 ${rank}"` 保持原样。新增 `--diff-ink` 用另起的 `td.diff-*` 规则。
- **空表/异常**：原样渲染已有内容；不伪造占位成绩，不补 AP/DX Score/排名/曲线。

#### 6.1 桌面（>720px）

```css
.bubble table.md{
  width:100%;max-width:100%;margin:20px 0;border-collapse:separate;border-spacing:0;
  border:1px solid var(--rule);border-radius:var(--radius-card);overflow:hidden;
  background:var(--surface);color:var(--text);box-shadow:var(--shadow-note);
  font-family:var(--font-sans);font-size:13.5px;font-weight:400;line-height:1.6;letter-spacing:.01em;
  font-variant-numeric:tabular-nums lining-nums;
}
.bubble table.md th,.bubble table.md td{
  padding:12px 14px;text-align:left;vertical-align:middle;white-space:normal;
  overflow-wrap:anywhere;word-break:normal;border-bottom:1px solid var(--rule);background:transparent;
}
.bubble table.md thead th{
  padding:10px 14px;background:var(--paper-2);color:var(--text-2);
  font-family:var(--font-sans);font-size:12px;font-weight:700;line-height:1.5;letter-spacing:.04em;
  border-bottom:1px solid var(--rule-strong);
}
.bubble table.md tbody tr:last-child td{border-bottom:0}
.bubble table.md tbody tr:hover td{background:transparent} /* 永远关闭：非交互行不假 hover */

/* 数字列右对齐（表头与单元格一致）；只对齐已识别的真实列 */
.bubble table.md th[data-col="score"],.bubble table.md th[data-col="req"],.bubble table.md th[data-col="rate"]{text-align:right;white-space:nowrap}
.bubble table.md td[data-col="score"],.bubble table.md td[data-col="req"],.bubble table.md td[data-col="rate"]{text-align:right;white-space:nowrap}

.bubble table.md td[data-col="song"]{min-width:180px;color:var(--text);font-family:var(--font-serif);font-size:15.5px;font-weight:600;line-height:1.5;letter-spacing:.01em}
.bubble table.md td[data-col="song"] .cellValue{font:inherit}

.bubble table.md td[data-col="score"]{color:var(--text);font-family:var(--font-numeric);font-weight:700}
.bubble table.md td[data-col="score"] .cellValue{
  display:inline-block;color:var(--text);font-family:var(--font-numeric);font-size:18px;font-weight:700;line-height:1.15;
  letter-spacing:.01em;font-variant-numeric:tabular-nums lining-nums;font-feature-settings:"tnum" 1,"lnum" 1;
}
.bubble table.md td[data-col="req"]{color:var(--text-2);font-family:var(--font-numeric);font-size:14.5px;font-weight:600;line-height:1.3}
.bubble table.md td[data-col="rate"]{font-family:var(--font-numeric);font-size:15.5px;font-weight:700;line-height:1.2}
.bubble table.md td[data-col="rate"] .cellValue{display:inline-flex;align-items:center;justify-content:flex-end;font:inherit;color:var(--text)}
.bubble table.md .cellLabel{display:none}
.bubble table.md .cellValue{display:inline}

/* 真实难度签：高对比实底彩签，取代旧版 7px 小旗 */
.bubble table.md td.has-diff .cellValue::before{content:none !important;display:none !important}
.bubble table.md td.has-diff .cellValue{
  display:inline-flex;align-items:center;gap:0;padding:3px 8px 2px;border:1px solid var(--diff-edge);
  border-radius:var(--radius-tag);background:var(--diff-paper);color:var(--diff-ink);
  font-family:var(--font-sans);font-size:12px;font-weight:700;line-height:1.35;letter-spacing:.035em;
  white-space:nowrap;box-shadow:none;
}
/* 既有五条 td.diff-*{--diff-paper…} 原样保留，以下另起规则补文字色 */
td.diff-basic{--diff-ink:#0a1f3d}
td.diff-advanced{--diff-ink:#0a1f3d}
td.diff-expert{--diff-ink:#0a1f3d}
td.diff-master{--diff-ink:#000000}
td.diff-remaster{--diff-ink:#0a1f3d}

/* 真实评级章：至少 12px，矩形小印章，整列统一 -2°，不与内容随机歪斜 */
.rankStamp{
  display:inline-block;margin-left:8px;padding:0 7px;border:1.5px solid var(--accent);border-radius:var(--radius-stamp);
  background:transparent;color:var(--accent-deep);vertical-align:middle;
  font-family:var(--font-numeric);font-size:12.5px;font-weight:700;line-height:20px;letter-spacing:.045em;
  white-space:nowrap;font-variant-numeric:tabular-nums lining-nums;
  transform:rotate(-2deg);transform-origin:center;
}
.rankStamp.is-top{background:var(--accent);color:var(--paper);border-color:var(--accent)}
```

- 桌面普通未识别表格仍使用同一份纸表样式（圆角、浅表面、无 hover）；其数字列不擅自右对齐；普通表格最后列如果是数字但没有规范表头，也绝不被当作成绩列推导任何签/章。手机回退规则见 §6.2。
- 表格纸面 `overflow:hidden` 用于裁圆角。评级章有 8px 左外边距、单元格右内边距 14px，旋转只在局部 ±1px 内；确保不裁章。若浏览器实测基线边缘裁切，把 `overflow:hidden` 改成 `overflow:visible` 并保留 `border-radius` 加 `background-clip:padding-box`，不要删旋转/缩小字。
- **数值层级**：桌面单曲 Rating 18px/700（≥邻列 15.5 的 1.15×），手机 28px/700；达成率与评级是紧随其后的第二组数字；定数/难度不抢 Rating。数字族始终 `--font-numeric`，不可用时落到系统 sans，不能落回衬线或等宽。`--font-mono` 不再用于任何成绩数字。

#### 6.2 手机（≤720px）——普通表格回退

```css
@media (max-width:720px){
  .bubble table.md{display:block;width:100%;max-width:100%;margin:16px 0;border:0;border-radius:0;background:transparent;box-shadow:none;overflow:visible;font-size:13px}
  .bubble table.md thead{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);clip-path:inset(50%);white-space:nowrap;border:0}
  .bubble table.md tbody{display:flex;flex-direction:column;gap:8px}
  .bubble table.md tr{display:block;padding:10px 12px;border:1px solid var(--rule);border-radius:var(--radius-control);background:var(--surface);box-shadow:none}
  .bubble table.md td{
    display:grid;grid-template-columns:minmax(68px,27%) minmax(0,1fr);column-gap:8px;align-items:baseline;
    padding:5px 0;border:0;border-bottom:1px solid var(--rule);text-align:left;white-space:normal;overflow-wrap:anywhere;background:transparent;
  }
  .bubble table.md td:last-child{border-bottom:0}
  .bubble table.md .cellLabel{display:block;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:600;line-height:1.5;letter-spacing:.01em}
  .bubble table.md .cellValue{display:block;min-width:0;color:var(--text);font-family:var(--font-sans);font-size:13px;font-weight:500;line-height:1.55}
  .bubble table.md td[data-role="primary"]{display:block;padding:2px 0 7px}
  .bubble table.md td[data-role="primary"] .cellLabel{font-size:12px}
  .bubble table.md td[data-role="primary"] .cellValue{font-family:var(--font-serif);font-size:17px;font-weight:700;line-height:1.45}
  .bubble table.md td[data-role="metric"] .cellValue{font-family:var(--font-numeric);font-weight:700;font-size:14px;font-variant-numeric:tabular-nums}
}
```

#### 6.3 手机（≤720px）——已识别的成绩账行（`data-ledger="score"`）

**网格布局**：`tr` 本体变成 4 列 grid，`tr` 的视觉顺序固定为：曲名（行1左）→ 难度+定数（行2左）→ 达成率+评级章（行3左）；单曲 Rating 在行1–3右侧跨行，成为第一视觉锚点；其他多余列（`extra`）自动堆到下方，不溢出。thead 仍保留屏幕阅读器可访问列名，只是视觉隐藏。**DOM 内文本不改**，只通过 CSS 重排。

```css
@media (max-width:720px){
  .bubble table.md[data-ledger="score"]{display:block;width:100%;max-width:100%;margin:16px 0;border:0;border-radius:0;background:transparent;box-shadow:none;overflow:visible}
  .bubble table.md[data-ledger="score"] thead{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);clip-path:inset(50%);white-space:nowrap;border:0}
  .bubble table.md[data-ledger="score"] tbody{display:flex;flex-direction:column;gap:10px}
  .bubble table.md[data-ledger="score"] tbody tr{
    display:grid;grid-template-columns:auto auto minmax(0,1fr) max-content;
    grid-template-areas:
      "song song song score"
      "diff req  req  score"
      "rate rate rate score";
    align-items:center;column-gap:8px;row-gap:5px;
    padding:11px 13px 11px 14px;border:1px solid var(--rule);border-radius:var(--radius-card);
    background:var(--surface);box-shadow:var(--shadow-note);
  }
  .bubble table.md[data-ledger="score"] tbody tr:hover td{background:transparent}
  .bubble table.md[data-ledger="score"] tr > td{display:block;min-width:0;margin:0;padding:0;border:0;background:transparent;text-align:left;vertical-align:baseline;white-space:normal}

  .bubble table.md[data-ledger="score"] td[data-col="song"]{grid-area:song;align-self:end;color:var(--text);font-family:var(--font-serif);font-size:17px;font-weight:700;line-height:1.35;letter-spacing:.005em;overflow-wrap:anywhere}
  .bubble table.md[data-ledger="score"] td[data-col="song"] .cellLabel{display:none}
  .bubble table.md[data-ledger="score"] td[data-col="song"] .cellValue{display:inline;font:inherit;color:inherit}

  .bubble table.md[data-ledger="score"] td[data-col="score"]{grid-area:score;align-self:center;justify-self:end;text-align:right;white-space:nowrap}
  .bubble table.md[data-ledger="score"] td[data-col="score"] .cellLabel{display:block;margin:0 0 1px;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:600;line-height:1.35;letter-spacing:.01em}
  .bubble table.md[data-ledger="score"] td[data-col="score"] .cellValue{
    display:block;color:var(--text);font-family:var(--font-numeric);font-size:28px;font-weight:700;line-height:1.05;letter-spacing:.01em;
    font-variant-numeric:tabular-nums lining-nums;font-feature-settings:"tnum" 1,"lnum" 1;
  }

  .bubble table.md[data-ledger="score"] td[data-col="diff"]{grid-area:diff;justify-self:start;align-self:center}
  .bubble table.md[data-ledger="score"] td[data-col="diff"] .cellLabel{display:none}
  .bubble table.md[data-ledger="score"] td[data-col="diff"] .cellValue{
    display:inline-flex;align-items:center;padding:4px 8px 3px;border:1px solid var(--diff-edge);border-radius:var(--radius-tag);
    background:var(--diff-paper);color:var(--diff-ink);font-family:var(--font-sans);font-size:12px;font-weight:700;line-height:1.25;letter-spacing:.04em;white-space:nowrap;
  }
  .bubble table.md[data-ledger="score"] td.has-diff .cellValue::before{content:none !important;display:none !important}

  .bubble table.md[data-ledger="score"] td[data-col="req"]{grid-area:req;justify-self:start;display:flex;align-items:baseline;gap:4px;white-space:nowrap;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:600;line-height:1.3}
  .bubble table.md[data-ledger="score"] td[data-col="req"] .cellLabel{display:inline;color:var(--text-3);font:inherit}
  .bubble table.md[data-ledger="score"] td[data-col="req"] .cellValue{display:inline;color:var(--text);font-family:var(--font-numeric);font-size:14px;font-weight:700;line-height:1.2;letter-spacing:.01em}

  .bubble table.md[data-ledger="score"] td[data-col="rate"]{grid-area:rate;justify-self:start;display:flex;align-items:baseline;flex-wrap:wrap;gap:1px 6px;white-space:nowrap;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:600;line-height:1.3}
  .bubble table.md[data-ledger="score"] td[data-col="rate"] .cellLabel{display:inline;color:var(--text-3);font:inherit}
  .bubble table.md[data-ledger="score"] td[data-col="rate"] .cellValue{display:inline-flex;align-items:center;color:var(--text);font-family:var(--font-numeric);font-size:19px;font-weight:700;line-height:1.2;letter-spacing:.01em;font-variant-numeric:tabular-nums lining-nums}
  .bubble table.md[data-ledger="score"] .rankStamp{font-size:12px;line-height:18px;padding:0 6px;margin-left:6px}

  /* 任意额外列：堆叠在卡片底部，每列占满整行，绝不挤出视口 */
  .bubble table.md[data-ledger="score"] td[data-col="extra"]{
    grid-column:1 / -1;display:grid;grid-template-columns:minmax(64px,27%) minmax(0,1fr);column-gap:8px;align-items:baseline;
    padding-top:7px;margin-top:2px;border-top:1px solid var(--rule);
  }
  .bubble table.md[data-ledger="score"] td[data-col="extra"] .cellLabel{display:block;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:600;line-height:1.5}
  .bubble table.md[data-ledger="score"] td[data-col="extra"] .cellValue{display:block;min-width:0;color:var(--text);font-family:var(--font-sans);font-size:13px;font-weight:500;line-height:1.55;overflow-wrap:anywhere}
}
```

**手机验收要点**

- 视口 390×844 时，纸页内容宽约 338px；成绩卡内宽约 311px，其中 Rating 列 `max-content` 约 80–90px，左侧三行仍留约 220px。曲名 17px serif/700 最多两行（不截断、不省略号）；难度签 +「定数 数值」同排；达成率 19px 700 + 12px 评级章同排或自动折到第二小行，绝不横溢出卡。多余列自动落到整行，任意列数都不造成 `docWidth > innerWidth`。
- 行高目标：单行曲名时卡片约 **103–110px**；旧版同场景卡片行高明显更高（基线截图/测量见 AUDIT）。不写死 `height`、不裁字；如出现长曲名/多列而变高，应保内容完整，不以省略号牺牲成绩信息。390×844 同一演示场景至少 **3 条完整账行**（含真实表数据）在日志可见区，不靠横滑。
- 真实难度五色只在 `td.has-diff` 的签上使用（含手机）；数值、顶栏、按钮、回答正文永不用难度色。评级章由真实达成率派生，仅 `SSS/SSS+` 实底；不要给每行随机旋转，统一 `-2deg`。
- **与旧 QA 的已知耦合**：`scripts/webui_conversation_check.cjs` 的 check 11 断言 `getComputedStyle(tr).display === 'block'`。新账行使用 `tr{display:grid}` 时，由实现/验证成员将该断言改为等价结构+几何断言（例如 `display` 属于 `grid` 且行上下分离、完整卡片可见、无横向溢出），保持“手机卡片表不横向滚动、部分完成/失败原因保留”的原意；不可直接删检查或放宽整个 QA。若本阶段不准备更新 QA，只能对未识别表格保守使用旧 block 回退，但这**不满足**已识别成绩表的 P0 目标，需明确记录为未完成，不能伪装通过。详情见 Iteration Guide / Known Gaps。

### 7. 工具轨迹 → 核对脚注（Tool Trail）

工具不再是一排带钻石点的胶囊；它属于回答的“核对脚注”，低噪、成列、靠文字与色形表达诚实状态。DOM 保持 `.tools > .toolItem > span.tool[data-name]（.toolName + .toolState）`，失败再加 `.toolReason`；不要改成按钮，不要加 `cursor:pointer`、不响应 hover。`toolLabel()` 中文名与 16 项映射全部保留。

```css
.tools{display:flex;flex-direction:column;align-items:flex-start;gap:6px;margin:12px 0 0;max-width:100%}
.toolItem{display:flex;flex-direction:column;align-items:flex-start;gap:3px;max-width:100%}
.tool{
  display:inline-flex;align-items:center;gap:6px;min-height:26px;padding:1px 0;border:0;border-radius:0;background:transparent;
  color:var(--text-2);font-family:var(--font-sans);font-size:12.5px;font-weight:600;line-height:1.6;letter-spacing:.01em;
}
.tool::before{display:inline-grid;place-items:center;flex:0 0 auto;width:10px;height:10px;border-radius:50%;background:transparent;transform:none;font-family:var(--font-sans);line-height:1}
.toolState{font-weight:500;color:var(--text-3)}
.tool.run{color:var(--text-2);font-weight:600;animation:none}
.tool.run::before{content:"";border:1.5px solid var(--accent);background:transparent;animation:breathe 1.25s var(--ease) infinite}
.tool.run .toolState{color:var(--text-2)}
.tool.ok{color:var(--text-2);border:0;background:transparent}
.tool.ok::before{content:"✓";width:11px;height:11px;border-radius:0;color:var(--ok);font-family:var(--font-sans);font-size:12px;font-weight:700;line-height:1}
.tool.ok .toolState{color:var(--text-3)}
.tool.fail{color:var(--bad-deep);font-weight:600;border:0;background:transparent}
.tool.fail::before{content:"×";width:11px;height:11px;border-radius:0;color:var(--bad);font-family:var(--font-sans);font-size:13px;font-weight:700;line-height:1}
.tool.fail .toolState{color:var(--bad-deep);font-weight:600}
.toolReason{
  margin:1px 0 3px 17px;max-width:min(100%,760px);padding:0 0 0 10px;border:0;border-left:2px solid var(--bad-rule);
  background:transparent;color:var(--bad-deep);font-family:var(--font-sans);font-size:12.5px;font-weight:500;line-height:1.65;
  letter-spacing:.01em;white-space:normal;overflow-wrap:anywhere;text-wrap:pretty;
}
```

| 状态 | 条件 | 形状 + 文字 | 颜色 | 对用户承诺 |
| --- | --- | --- | --- | --- |
| 进行中 `.tool.run` | `tool_start` 且未收到结束 | 细空心环（可呼吸，1.25s，低幅；reduced motion 静止）+ `toolName` + `进行中` | 正文 `--text-2`；环 `--accent`；无底无边 | 只代表这一项正在核对，不伪造进度条/百分比 |
| 已完成 `.tool.ok` | `tool_end.ok === true` | 小 ✓ + `toolName` + `已完成` | 名字 `--text-2`、状态 `--text-3`、✓ `--ok`；无底无边 | 仅由服务端事件确认后出现；不靠颜色单独表示 |
| 未成功 `.tool.fail` | `tool_end.ok === false` 或刷新恢复时未完成 | 小 × + `toolName` + `未成功`；另起一行 `.toolReason` 完整失败原因，左 2px 红线 | 名称/状态/原因 `--bad-deep`；× `--bad`；无红底胶囊 | 原因始终可见（不是 hover title），可读、可选中、可复制；不把失败藏掉；由 JS 决定是否提供整答重试 |
| 已停止/中途刷新恢复 | 请求被 stop 或恢复时仍 run | 沿用 `.tool.fail`，原因使用现有恢复文案（页面刷新时未返回等） | 同上 | 不显示 spinner 假装还在运行 |
| 重试整个回答 `.retryWhole` / `.retry` | server 标记 partial/retryable 或错误可重试 | 独立可聚焦按钮，≥44px，文本「重试这条」/「重试」按现有 JS | 见 §2；红系轮廓不是填充大块 | 只重跑既有请求/复用原问题，不新增工具、不省去失败说明 |

- **44px**：工具本身是只读脚注（非交互），保持 26–32px 行高；所有真正的操作（重试、复制、跳转、发送、设置）≥44px。不要为了“像按钮”把非交互脚注撑成 44px 并加 hover，那会误导可点。手机 `.toolReason` 同样完整显示，仅 `margin-left:15px`，可自然折行。
- **状态时序**：流式开始 `tools` 插入到 bubble 与 meta 之间；`tool_end` 按原逻辑原地更新状态（`finishToolPill` 会替换 `className` 与 `.toolState` 文本，并可能更新/补齐 reason；以实际函数为准），完成后整行保持；回答收尾 `.finishHint` 汇总 `完成 / 部分完成 · x.xs · n 步`。不要用 CSS 假造“已完成”，不更改 `TOOL_FALLBACK`、`TOOL_LABELS` 或持久化结构。

### 8. 输入坞（Composer）

**浮起的纸卡**，不再是横贯纸页的“稿纸下缘”：`.composer` 本身背景透明、无顶边框；圆角只给 `.inputWrap`。删除 `.composerTag`；`#toBottom` 仍放在 `.composer` 的 `has-jump` 预留带内。

```css
.composer{position:relative;flex:0 0 auto;padding:8px var(--page-pad) max(14px,env(safe-area-inset-bottom));border-top:0;background:transparent;color:var(--text)}
.composer.has-jump{padding-top:48px}
.composer > .toBottom{position:absolute;right:var(--page-pad);top:6px}
.inputWrap{
  display:flex;flex-direction:column;gap:4px;width:100%;max-width:var(--content-max);margin:0 auto;
  padding:12px 12px 8px 16px;background:var(--surface);border:1px solid var(--rule);border-radius:var(--radius-dock);
  box-shadow:var(--shadow-dock);
  transition:border-color var(--dur-fast) var(--ease),box-shadow var(--dur-fast) var(--ease),background-color var(--dur-fast) var(--ease);
}
.inputWrap:focus-within{
  border-color:var(--accent);
  box-shadow:0 0 0 3px var(--focus-halo),var(--shadow-dock);
  background:var(--surface);
}
.inputWrap textarea{
  width:100%;min-height:27px;max-height:170px;margin:0;padding:0;resize:none;outline:none;border:0;background:transparent;color:var(--text);
  font-family:var(--font-sans);font-size:16px;font-weight:400;line-height:1.7;letter-spacing:0;
}
.inputWrap textarea::placeholder{color:var(--placeholder);opacity:1}
.inputWrap textarea:focus,.inputWrap textarea:focus-visible{outline:none}
.composerBar{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:44px}
.hintKeys{display:flex;align-items:center;gap:4px;flex:1 1 auto;min-width:0;overflow:hidden;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:500;line-height:1.5;letter-spacing:.01em;white-space:nowrap;text-overflow:ellipsis}
.kbd{display:inline-block;padding:0 5px;border:1px solid var(--rule);border-radius:5px;background:var(--paper);color:var(--text-2);font-family:var(--font-mono);font-size:11.5px;font-weight:500;line-height:19px}
.composerRight{display:flex;align-items:center;gap:4px;flex:0 0 auto;margin-left:auto}
.charCount{padding-right:6px;color:var(--text-3);font-family:var(--font-numeric);font-size:12px;line-height:1.5;font-variant-numeric:tabular-nums}
.charCount.warn{color:var(--warn);font-weight:600}
.clearBtn{display:grid;place-items:center;width:44px;height:44px;padding:0;border:0;border-radius:12px;background:transparent;color:var(--text-3);line-height:1;cursor:pointer;transition:background-color var(--dur-fast) var(--ease),color var(--dur-fast) var(--ease)}
.clearBtn svg{display:block;width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round}
@media (hover:hover){.clearBtn:hover{background:var(--accent-wash);color:var(--accent)}}
.foot{display:flex;align-items:center;justify-content:center;gap:12px;flex-wrap:wrap;width:100%;max-width:var(--content-max);margin:6px auto 0;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:500;line-height:1.5;letter-spacing:.02em}
```

| 状态/元素 | 规格与行为 |
| --- | --- |
| 默认空输入 | `.inputWrap` surface/纸面浮起；placeholder 原文 `想问什么？比如：系ぎて MASTER 的定数是多少`（紧凑占位仍由现 JS 在手机阅读态切为 `问定数、Rating 或练习曲…`）；`#send:disabled`；无 clear、无 charCount（hidden）；占位对比 5.87/7.8 |
| 用户输入 | textarea sans16/1.7，自动增高至 170px；有值且可输入时显示 44px 清空键和 `#charCount`；≥3900 字 `.warn` 用 `--warn`；不出现假发送/输入框 hover 上浮 |
| 聚焦 | `.inputWrap:focus-within` 用 2px IKB 边 + 3px `--focus-halo` + 浮起阴影；暗色 `--accent #8daeff` 边 + 淡蓝 halo；对比/可见性明确，textarea 不另画第二圈 |
| 发送中 requesting | `#send` hidden，`#stop` 显示（44px 红轮廓）；输入框仍可编辑草稿但 Enter 不发送（由 JS `asking` 控制）；已有答案流式更新不自动抢滚动（保留 nearBottom 逻辑）；工具真实状态流转 |
| 停止生成 | 用户按 Esc/点停止后采用既有 `已停止生成` 错误卡，原部分回答保留（若有），`.retry` 可重试原问题；不要伪造完成元信息；`#stop` hidden，`#send` 按当前输入恢复 |
| 回看历史 `has-jump` | 日志上滚离开底部时 `#toBottom` 出现；`.composer` 增加 48px 上内距带，按钮落在带内不遮正文或输入坞；点击回底后隐藏并移除 padding（由现 JS）；不改变 #log 与 composer 的相邻不重叠关系 |
| 文件模式 `body.fileMode` | 保留启用中的提示/禁用态（opacity .6），输入/示例/发送禁用；欢迎替换为 fileModeCard；不要另造“假装能用”的输入状态；连接服务后正常态恢复 |
| 安全区 | 手机 `.composer{padding:8px 14px max(10px, env(safe-area-inset-bottom))}`，`viewport-fit=cover` 若原 meta 已有则保持；浮起纸卡阴影不可被底部安全区裁切；`textarea` 16px 防止 iOS 聚焦自动放大 |

- **提示语与信任句**：`.hintKeys` 桌面保留 `Enter 发送 · Shift+Enter 换行 · Esc 停止`，kbd 是功能提示不是装饰；手机空间省时可以隐藏 hint（保留 aria-describedby），但输入框 `aria-describedby="inputHint"` 不删。`.foot` 只在底部显示一次 `数字由本地程序算 · 不靠模型记`，12px muted、居中、不抢戏；**手机阅读态不再隐藏 `.foot`**（删除 `.has-conversation .foot{display:none}`），高度预算已含它；长页面里它始终固定在输入坞下方（不是悬浮遮挡）。如屏幕极矮（<640px 高）可仅在 `@media(max-height:640px)` 隐藏 `#sessionHint` 并保留 `aria-describedby`，不能默认隐藏。
- `#charCount` 等不可见时 `hidden` + `[hidden]{display:none!important}` 保持。发送按钮内文字「发送」保留，不用只有图标。

### 9. 真代码与验算纸（Code / Calc）

两者是不同材料：**真代码 = 沉静的深墨嵌入；验算 = 浅洗蓝纸片**。`codeBlock()` 已有 `looksLikeArithmetic(text)` gating：单行 ≤200 字符、含数字/四则符号或箭头、不是代码关键字 → `.code.calc` + 标签 `验算 / 代入`；其余 `.code` + 标签 `代码`。不要更改检测、标签或复制逻辑。

```css
.code{margin:18px 0;border:1px solid var(--code-rule);border-radius:var(--radius-code);background:var(--code-bg);color:var(--code-ink);overflow:hidden;box-shadow:none}
.codeBar{display:flex;align-items:center;justify-content:space-between;gap:10px;min-height:40px;padding:0 6px 0 16px;background:transparent;color:var(--code-muted);border-bottom:1px solid var(--code-rule)}
.codeLang{color:var(--rail-accent);font-family:var(--font-mono);font-size:12px;font-weight:500;line-height:1.5;letter-spacing:.05em;text-transform:none}
.codeCopy{min-width:52px;min-height:44px;padding:0 12px;border:1px solid var(--code-rule);border-radius:10px;background:transparent;color:var(--code-ink);font-family:var(--font-sans);font-size:12.5px;font-weight:600;line-height:1.5;letter-spacing:.02em;cursor:pointer;transition:background-color var(--dur-fast) var(--ease),color var(--dur-fast) var(--ease),border-color var(--dur-fast) var(--ease)}
@media (hover:hover){.codeCopy:hover{background:rgba(255,255,255,.08);color:var(--code-ink);border-color:var(--code-rule)}}
.bubble .code pre{margin:0;padding:14px 17px 17px;border:0;border-radius:0;background:transparent;color:var(--code-ink);font-family:var(--font-mono);font-size:13.5px;line-height:1.75}
.bubble .code code{color:inherit;background:transparent}

.code.calc{border-color:var(--rule);border-radius:16px;background:var(--accent-wash);color:var(--text);box-shadow:none}
.code.calc .codeBar{min-height:36px;background:transparent;color:var(--text-2);padding-left:16px;border-bottom:1px solid var(--rule)}
.code.calc .codeLang{color:var(--text-2);font-family:var(--font-sans);font-size:12px;font-weight:600;letter-spacing:.04em}
.code.calc .codeCopy{color:var(--accent-deep);border-color:var(--rule-strong);background:transparent}
@media (hover:hover){.code.calc .codeCopy:hover{background:var(--button);color:#fff;border-color:var(--button)}}
.code.calc pre,.bubble .code.calc pre{padding:12px 16px 14px;background:transparent;color:var(--text);font-family:var(--font-sans);font-weight:500;font-size:14px;line-height:1.75;letter-spacing:.01em;font-variant-numeric:tabular-nums;white-space:pre-wrap;overflow-wrap:anywhere}
```

- **状态**：真代码块默认、hover（复制键背景微亮，不改变整块深墨）、copy 成功 toast「已复制代码」、复制失败 toast 由现有逻辑处理；验算纸 copy 成功同样提示。`pre`/`code` 的正文可被用户选择。长代码只在代码块内部横滚（`overflow:auto` 继承），不得撑宽纸页。手机 `.code{margin:16px 0;border-radius:16px}`，代码 `font-size:12.5px;line-height:1.8;padding:12px 14px 14px`，`.codeBar{padding-left:13px;padding-right:4px}`，calc 同上 sans13.5px。
- **颜色预算**：真代码块不是强调色容器，`.codeBar` **禁止** `background:var(--button)` / IKB 实心；语言标签 `--rail-accent` 对深墨高对比，复制键 44px 幽灵按钮。验算纸不是深墨，不用 mono 假装代码；它的强调只在可复制文字与链接，底色是轻洗蓝纸。

### 10. 加载、空状态、恢复提示、Toast 与无障碍播报

| 场景 | 视觉/结构 | 文案与 ARIA | 动效 |
| --- | --- | --- | --- |
| 页面初始加载/健康检查 | `#chipSvc` 等状态点默认中性，不整页 skeleton，不出现假数据占位表；欢迎工作台立刻可读可填（静态真实内容） | `.chipSvc` 等原有 `…` 到真实值由 JS 更新；无新建 loading 文案 | 初始不编排；状态点颜色即时 |
| 等待回答 | `.bubble.typing` 保留，三条小横条 accent 色，不用整块 shimmer、不用渐变骨架；工具在下面按真实事件列出 | 行 `aria-busy=true`；独立 `#srStatus` 只在真正开始/完成/失败时播报；typing dots `.dots` 无文本 | `barPulse` 1.1s 可改为 1.25s 低幅；reduced-motion 静态斜杠/三条实线，不得变成不可见 |
| 回答流式 | 安全增量 `renderMarkdown(bot.raw)` 替换气泡内容；不在流结束前加入完成耗时/复制/假章 | 不逐字播报，不移动焦点 | 新内容不需逐条入场；不改变 `scrollToBottom` 逻辑 |
| 空输入/空会话 | 初始欢迎即空状态；`#messages:empty{display:none}`；不存在“无记录卡”装饰 | 五条示例真实可点；`#welcome[hidden]` 时不占布局 | 无 |
| 回答为空 | 沿用 JS 返回的「（没有返回内容）」文本，以正常回答字体显示；不补造答案或占位表 | raw 为空不显示复制按钮（左靠现有逻辑） | 无 |
| 部分完成 | `.finishHint.partial` 红色系加粗提示；`.act.retryWhole` 轮廓按钮；原始答案/工具列表保留在上方；错误卡不替换正文 | 文案由 JS 生成：`部分完成 · x.xs · n 步 · k 步未成功`；`aria-busy` 结束移除；可重试按钮文本「重试这条」 | 状态切换即时淡入即可 |
| 整体失败（无 raw） | `.errTitle` sans20/700 `--bad`；下方 `.err` 浅红纸卡（圆角14）放完整说明；可重试则 44px 按钮；不画大红叉插画 | 现有错误标题/说明/按钮文案按原映射保留（如「请求超时」「需要访问口令」「服务未响应」「服务返回错误」等）；401/403 的可操作入口只由白名单提供 | 无剧烈抖动 |
| 部分失败后重试中 | 旧的错误/部分记录按现 JS 被替换为新的请求状态；不叠加双份答案；旧工具原因不假装还在 | 沿用原 `retryFrom` 链与 `aria-busy` | 新回答正常节流进入 |
| 停止生成 | 错误标题「已停止生成」，说明这次请求已经取消；若有已生成的 raw 保留在错误标题上方；可重试 | 由 `finishWithError` 现有逻辑；不加新文案 | 无 |
| 刷新恢复 | 从 sessionStorage 白名单重建；完整回答调用 `finishTerminal({restore:true})` 保留耗时/步数/工具；存储中 `streaming` 恢复为「回答可能不完整」错误卡；恢复时不发起任何网络请求/工具调用 | 原有 `回答可能不完整` + 说明；未返回工具变 `.tool.fail` + 页面刷新原因；不伪造完成态/新 ratings | 恢复后不重播所有消息入场（可无动画）；仅正常新消息进入有 220ms 微动 |
| 新对话/清空 | 原生 `window.confirm` 保留（P0 不改）；用户确认后显示欢迎工作台、清空 #messages、隐藏 toBottom、重置草稿与 session；焦点回输入；toast「已开始新对话」 | confirm 原文不改；toast `#toast` polite | toast 140ms 淡入上移 4px；不延迟清理 |
| Toast | fixed 底部居中，`max-width:calc(100vw - 32px)`，`padding:10px 16px;border:1px solid var(--rail-accent);border-radius:var(--radius-control);background:var(--text);color:var(--paper);font:500 13px/1.6 var(--font-sans);box-shadow:var(--panel-shadow)`；z-index 60 保留。移动端 bottom 用 `calc(18px + env(safe-area-inset-bottom))`，不覆盖关键控件超过 1.6s | `#toast` aria-live polite；现有 1600ms 自动隐藏；不把 toast 当错误唯一载体 | 进场 140ms 淡入 translate(-50%,4px)→0；无循环 |
| 屏幕阅读器 | `#srStatus` 保持 `.sr-only`，role=status polite atomic；不重复播报流式增量；错误可见文本与 aria 信息一致 | 不用 `aria-hidden` 盖住真实错误/工具原因；头像/装饰 svg 的 aria-hidden 保留 | — |

```css
/* 输入坞错误/加载统一样式覆盖 */
.bubble.typing{display:inline-flex;align-items:center;width:auto;min-height:30px;margin:2px 0;padding:0;border:0;border-radius:0;background:transparent;box-shadow:none}
.bubble.typing .dots{display:inline-flex;align-items:center;gap:5px}
.bubble.typing .dots i{display:block;width:18px;height:3px;border-radius:999px;background:var(--accent);transform-origin:left center;animation:barPulse 1.2s ease-in-out infinite}
.bubble.typing .dots i:nth-child(2){animation-delay:.15s}
.bubble.typing .dots i:nth-child(3){animation-delay:.3s}

.errTitle{display:block;margin-top:16px;color:var(--bad);font-family:var(--font-sans);font-size:20px;font-weight:700;line-height:1.45;letter-spacing:.01em}
.msg.bot .bubble > .errTitle:first-child{margin-top:0}
.msg.bot .bubble > .errTitle:not(:first-child){margin-top:16px}
.err{display:flex;align-items:center;gap:10px;flex-wrap:wrap;width:100%;margin-top:10px;padding:10px 12px 10px 14px;border:1px solid var(--bad-rule);border-radius:var(--radius-control);background:var(--bad-wash);color:var(--bad-deep);font-family:var(--font-sans);font-size:13px;font-weight:400;line-height:1.7;letter-spacing:.01em}
.retry{flex:0 0 auto;min-width:44px;min-height:44px;padding:0 14px;border:1px solid var(--bad-rule);border-radius:12px;background:transparent;color:var(--bad-deep);font-family:var(--font-sans);font-size:12.5px;font-weight:600;line-height:1.5;letter-spacing:.02em;cursor:pointer;transition:background-color var(--dur-fast) var(--ease),color var(--dur-fast) var(--ease),border-color var(--dur-fast) var(--ease)}
@media (hover:hover){.retry:hover{background:var(--bad);border-color:var(--bad);color:var(--surface)}}
.err a{color:var(--bad-deep);text-underline-offset:3px}
.err button:focus-visible,.err a:focus-visible,.rankStamp:focus-visible{outline:2px solid var(--focus);outline-offset:3px}
.meta{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:6px;min-height:44px;color:var(--text-3);font-family:var(--font-sans);font-size:12px;font-weight:500;line-height:1.5;letter-spacing:.01em;font-variant-numeric:tabular-nums}
.msg.user .meta{min-height:0;margin-top:4px}
.meta .act{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;margin:0;padding:0 8px;border:0;border-radius:12px;background:transparent;color:var(--text-2);font-family:var(--font-sans);font-size:12.5px;font-weight:600;line-height:1.5;letter-spacing:.02em;cursor:pointer;text-decoration:none;transition:color var(--dur-fast) var(--ease),background-color var(--dur-fast) var(--ease)}
@media (hover:hover){.meta .act:hover{color:var(--accent);background:var(--accent-soft)}.meta .act.retryWhole:hover{background:var(--bad-wash);color:var(--bad-deep)}}
.meta .finishHint{font-family:var(--font-sans);font-size:12px;font-weight:500;color:var(--text-3)}
.meta .finishHint.partial{color:var(--bad-deep);font-weight:600}
.meta .retryWhole{border:1px solid var(--bad-rule);color:var(--bad-deep);background:transparent;padding:0 12px;border-radius:12px}
.toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);z-index:60;max-width:calc(100vw - 32px);padding:10px 16px;border:1px solid var(--rail-accent);border-radius:var(--radius-control);background:var(--text);color:var(--paper);font-family:var(--font-sans);font-size:13px;font-weight:500;line-height:1.6;letter-spacing:.01em;box-shadow:var(--panel-shadow);animation:toastIn .14s var(--ease) both}
```

- **错误状态矩阵（视觉）**：`可重试` → 标题 + 浅红纸卡说明 + 44px 轮廓「重试」；`不可重试` → 仅标题 + 说明，不出现死按钮；`需口令` → 标题 + 说明 + 唯一白名单动作「填写访问口令」（点击 `openSettings(true)`），不自动弹窗；`已停止` → 「已停止生成」+ 保留部分 raw + 重试；`流中断无 done` → 「回答可能不完整」+ 说明建议重试（不是完成态）；`恢复的未完成记录` → 同样错误标题而不是 spinner。所有错误都同时有文字+（图标/色/边框）至少一种非颜色线索。旧错误映射和 JS 行为不改。
- **fileModeCard**：保持 `.fileModeCard` 所有教程文本与启动命令；改为 `max-width:760px;margin:24px auto;padding:28px 30px;border:1px solid var(--rule);border-radius:var(--radius-card);background:var(--surface);box-shadow:var(--shadow-dock)`；标题 sans24/700（不用 serif），段落/列表 sans14、`--text-2`；`pre` 深墨、radius12；操作按钮 44px、radius12；`.openBtn` 用 `--button`/白字，hover `--button-hover`。手机 padding22。

## Motion

**运动原则：静止是默认，动只用来解释状态变化。** Operate 模式不编排入场、不做滚动驱动叙事、不用弹簧/发光/3D 翻转；不用动效掩盖内容变化。所有 `transition/animation` 只落在 `transform / opacity / background-color / border-color / color / box-shadow` 等不触发布局重排的属性（高度自动增高的 textarea、状态展开由原有 JS 处理，不做 CSS `height` 动画）。

| 对象 | 触发 | 动效参数（token） | 说明 |
| --- | --- | --- | --- |
| 导航 New / 次级按钮 / 发送 / 停止 / 重试 / 复制 / 示例条 / 清空按钮 | hover、active、disabled 切换 | `background-color/color/border-color 140ms var(--ease)`；active `transform:translateY(1px) 80–100ms`；disabled 不变 | 只给 `@media (hover:hover)` 加 hover；触屏按下态用 `:active`，不残留假 hover |
| 输入坞 focus-within | 聚焦/失焦 | `border-color, box-shadow, background-color 160ms var(--ease)` | 清除 focus 后立即回到默认浮起阴影；不弹跳、不缩放 |
| 新消息进入 `.msg` | 新用户问题/新回答节点，恢复/重排不重播 | `msgIn 220ms var(--ease) both`：`opacity:0; transform:translateY(4px)` → `opacity:1; transform:none` | 仅 4px 上移，有节制；流式更新只重绘气泡内容，不对每条增量重复入场；用户要求减少动态或 `restore:true` 时可无位移只淡入或直接显示 |
| 工具 `.tool.run::before` | 收到 `tool_start` 未返回 | 空心环 `opacity/transform:scale` 轻呼吸 1.25s 循环，幅度小；状态变 ok/fail 后立即停止 | 真实事件驱动；不模拟假进度；reduced motion 下固定为可见空心环 |
| 回答等待 `.typing .dots i` | bot 正在等首字/后续 | 三条 18×3px 圆头横条 `barPulse 1.2s ease-in-out infinite`，错峰 .15s/.3s | 低幅透明度/缩放；不是渐变骨架/整个气泡闪动；收到首个 message 或终态由 JS 移除 |
| 打开设置 | 点击设置/需要口令操作 | scrim `fadeIn 140ms`；panel `panelIn 180ms var(--ease)`：opacity + translateY(-4px) → none | 不做全屏翻转/缩放；关闭可立即消失；焦点转移/Tab 陷阱/Esc 还原保持 |
| toast | 出现/自动隐藏 | `toastIn 140ms var(--ease) both`：opacity + translateY(4px) → none；隐藏由 JS 1600ms | 不循环，不阻塞 |
| toBottom 出现 | 用户上滚远离底部 | `opacity 140ms`，可位移 ≤4px；隐藏即生效 | 不把 `.has-jump` 48px 预留带做成弹跳/延迟，不能遮正文 |
| 回到/滚动到底 | JS `scrollToBottom` | 非减少动态时可用 `scroll-behavior:smooth` 或 `behavior:'smooth'`；减少动态时可强制 `auto` | 若 JS 传 smooth，使用 `matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'` 统一 helper；不改变“仅 near bottom 才自动跟随”的逻辑 |

```css
@keyframes msgIn{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
@keyframes barPulse{0%,100%{transform:scaleY(1);opacity:.35}50%{transform:scaleY(1.35);opacity:1}}
@keyframes breathe{0%,100%{opacity:.45;transform:scale(.88)}50%{opacity:1;transform:scale(1)}}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
@keyframes panelIn{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
@keyframes toastIn{from{opacity:0;transform:translate(-50%,4px)}to{opacity:1;transform:translate(-50%,0)}}
.msg{animation:msgIn var(--dur-enter) var(--ease) both}
.msg.restored,.msg.no-enter{animation:none} /* addMsg restore:true 可加类；或不加类由 builder 控制 */

@media (prefers-reduced-motion: reduce){
  *,*::before,*::after{animation-duration:.001ms !important;animation-iteration-count:1 !important;transition-duration:.001ms !important;scroll-behavior:auto !important}
  html:focus-within{scroll-behavior:auto}
  .msg{animation:none !important}
  .tool.run::before,.bubble.typing .dots i{animation:none !important}
  .tool.run::before{opacity:1;transform:none;border:1.5px solid var(--accent)}
  .bubble.typing .dots i{opacity:1;transform:none}
  .toast,.settings,.settingsScrim{animation:none !important}
  .actions button:active,#btnNew:active,.button:active{transform:none}
}
```

- **必须**保留 `prefers-reduced-motion` 兜底块（可沿用原 `.001ms` 写法并补足上面状态）；**必须**让 loading/进行中在 reduced-motion 下仍是可见的静态环/横条，不能因为动画结束而消失。
- 测试：不新增或延后阻塞页面的定时器；toast 1600ms、草稿 160ms、保存 140ms、播报 40ms 的现有计时不变。动画只影响视觉，不影响 JS 流程与可点击时机。

## Responsive Behavior

**断点：`wide > 1200px` / `compact ≤ 1200px` / `mobile ≤ 720px`。** 旧稿在 1150px 折叠；为让桌面模式下 1201px 起就有足够宽度给 780px 成绩表，把折叠断点上调到 1200px（或保留 1150 但补一档收窄 page-pad，验收边缘同样不能出现窄表/溢出）。浏览器缩放 200% 时按 CSS 视口落入相应档，不靠 JS 读 UA。

| 档位 | 壳 | 纸页 | 内容与消息 | 导航/状态 | 示例与输入 |
| --- | --- | --- | --- | --- | --- |
| **宽桌面 >1200**（验收 1440×900） | `body` grid：`--rail-w` + 主区；高 100dvh 不整页滚 | `main` 右/上/下 12px 间隙，圆角 26，纸页 1128×876@1440 | `--page-pad` 24–48；内宽 1032@1440（目标 1000–1040）；消息列 824 居中，body/成绩表 780；正文 38em；三道纸表 | rail 垂直：brand 38、状态卡 7% 白/圆角16、底部 New 跨两列奶油48、主题/设置两列次级 | 欢迎卡居中最大1040；示例 5 行 54px；输入坞 1040 浮起；foot 可见 |
| **紧凑 ≤1200**（721–1200，如平板竖屏 768） | `body` flex 列；topbar 变为顶部深蓝桌面栏（grid brand/actions 第一行，statusDock 全宽第二行） | `main{flex:1 1 0;min-height:0;margin:0 10px 10px;border-radius:24px;height:auto}` | 页面 padding 24；消息列 824 max、body 780 max；可用宽度不足时 `width:100%`，不强制 780 溢出；表格靠外层横滚兜底仅限宽普通表 | brand 27；状态卡横排一行：label、五状态 chip 均分、region、toggle；New 44 高奶油，主题/设置 44 高带字次级 | 欢迎卡宽度 100%；示例保留两行标签+描述 54px；输入坞满可用宽圆角26；foot 可见 |
| **手机 ≤720**（验收 390×844；最小 320） | 同上 topbar grid；默认状态卡折叠一行，展开由现有 toggle/`.expanded` 控制；只纸页内部 log 滚动 | 左右/下外边 8px；圆角24；宽 374@390；`flex:1 1 0;min-height:0`；不用固定高度 | `.page-pad:18px`（320 时 14px）；#log 内容宽 338@390；隐藏头像，`.msg` 单列，`.body` 100%；问题便签 max-width min(100%,560px)，bot正文 16.5px；成绩表 100% 302–338，账行 grid 卡片不横滚 | padding `10px 18px 8px`；brand 24；brand/actions 行 44；New 44 奶油；主题/设置 44×44 仅图标（文字仍为可访问名，可 `font-size:0`/图标独立尺寸，不 `display:none` 整个按钮）；状态折叠高 44–46，只显服务/Mock(若有)/地区/toggle，其余 chip 展开可见 | padding top 8；输入坞圆角26、内边距 `12px 12px 8px 16px`，textarea 16/1.7，bar 44，发送/停止44，底部 `max(10px,env(safe-area-inset-bottom))`；foot 12px **仍显示**；示例去编号/箭头，54px 行，完整 5/5 首屏 |
| **极窄 ≤350** | 仍用 mobile 规则 | page-pad 14；`rail-w` 不适用 | 账行 Rating 26px（仍 ≥16），难度签/定数可换行；任意多列表格 fallback 单列；长英文/中文 `overflow-wrap:anywhere` | 状态摘要只保留服务点+地区+toggle，Mock 开启时优先保留；动作按钮不挤出 | 标题 22px；示例 desc 允许两行；仍不水平滚动 |

### 手机壳层与输入坞参考（≤720，覆盖旧布局规则）

```css
@media (max-width:1200px){
  body{display:flex;flex-direction:column;height:100dvh;overflow:hidden;background:var(--desk)}
  header.topbar{grid-template-columns:auto minmax(0,1fr) auto;grid-template-areas:"brand . actions" "dock dock dock";display:grid;align-items:center;row-gap:8px;padding:10px 16px;flex:0 0 auto;overflow:visible;background:var(--desk)}
  .brand{grid-area:brand;padding:0}
  .brand h1{font-size:27px}
  .actions{grid-area:actions;display:flex;align-items:center;gap:6px;margin:0;padding:0}
  #btnNew{grid-column:auto;min-height:44px;height:44px;padding:0 14px 0 16px;border-radius:var(--radius-control);gap:10px}
  #btnTheme,#btnSettings{min-height:44px;height:44px;width:auto;padding:0 11px;white-space:nowrap;border-radius:var(--radius-control)}
  .statusDock{grid-area:dock;display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;grid-template-areas:"label chips region toggle";align-items:center;column-gap:10px;margin-top:0;min-width:0;padding:8px 10px 8px 14px;border-radius:var(--radius-card)}
  .railLabel{grid-area:label;padding:0}
  .statusBar{grid-area:chips;display:flex;flex-direction:row;align-items:center;min-width:0;gap:0}
  .statusBar .chip{flex:1 1 0;min-width:0;min-height:44px;padding:0 8px;border-bottom:0}
  .regionChip{grid-area:region;min-height:44px;min-width:0;padding-left:8px;border-bottom:0}
  #statusToggle{grid-area:toggle}
  main{flex:1 1 0;min-height:0;height:auto;width:auto;margin:0 10px 10px;border-radius:24px}
}
@media (max-width:720px){
  header.topbar{grid-template-columns:auto minmax(0,1fr) auto;padding:10px 18px 8px;row-gap:8px}
  .brand h1{font-size:24px}
  #btnNew{min-height:44px;height:44px;padding:0 12px 0 14px;font-size:13px;gap:8px}
  #btnTheme,#btnSettings{width:44px;min-width:44px;padding:0;justify-content:center;gap:0;font-size:0}
  #btnTheme svg,#btnSettings svg{width:19px;height:19px}
  .statusDock{display:flex;flex-wrap:nowrap;align-items:center;gap:6px;min-height:46px;padding:0 6px 0 12px;border-radius:14px;overflow:hidden}
  .statusDock:not(.expanded) .railLabel{display:none}
  .statusDock:not(.expanded) .statusBar{display:flex;flex:1 1 auto;flex-direction:row;align-items:center;gap:4px;min-width:0;overflow:hidden}
  .statusDock:not(.expanded) .statusBar .chip{display:none;min-height:44px;border:0;padding:0;flex:0 0 auto}
  .statusDock:not(.expanded) #chipSvc{display:flex}
  .statusDock:not(.expanded) #chipMock:not([hidden]){display:inline-flex;min-height:22px}
  .statusDock:not(.expanded) #statusToggle{margin-left:auto;flex:0 0 auto}
  /* 展开：由现有 JS 切换 .expanded / aria-expanded，全部状态可见，高度自然增长，不悬浮遮挡示例 */
  .statusDock.expanded{flex-wrap:wrap;height:auto;padding:10px 10px 8px 14px;align-items:flex-start}
  .statusDock.expanded .railLabel{display:block;flex:1 1 auto;min-height:44px;display:flex;align-items:center}
  .statusDock.expanded .statusBar{order:2;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));flex:1 1 100%;gap:0 12px}
  .statusDock.expanded .statusBar .chip{display:flex;min-height:44px;border-bottom:1px solid var(--rail-hair)}
  .statusDock.expanded .regionChip{order:3;flex:1 1 100%;min-height:44px;border-top:1px solid var(--rail-hair);padding:0}
  .statusDock.expanded #statusToggle{order:1;margin-left:auto}
  main{margin:0 8px 8px;border-radius:24px}
  :root{--page-pad:18px}
  .msg{display:block;padding:16px 0 14px}
  .msg .avatar{display:none}
  .msg .body{max-width:100%;width:100%}
  .msg.user .body{width:auto;max-width:min(100%,560px);align-items:flex-start}
  .welcome{display:block;min-height:0;padding:12px 0 8px}
  .heroLead{font-size:24px;line-height:1.4}
  .heroSub{font-size:13.5px;line-height:1.65}
  .suggestions{gap:6px}
  .suggestion{min-height:54px;padding:7px 10px 7px 12px}
  .suggestion .label{font-size:15px;line-height:1.4}
  .suggestion .desc{font-size:12.5px;line-height:1.5}
  .composer{padding:8px 14px max(10px,env(safe-area-inset-bottom))}
  .composer.has-jump{padding-top:44px}
  .composer > .toBottom{right:14px;top:4px}
  .foot{display:flex;font-size:12px;margin-top:6px;line-height:1.5}
  .has-conversation .foot{display:flex}
  .settings{top:10px;right:10px;width:calc(100vw - 20px);max-height:calc(100dvh - 20px);border-radius:24px}
  .settingsInner{padding:20px 20px 22px}
}
@media (max-width:350px){
  :root{--page-pad:14px}
  header.topbar{padding-left:14px;padding-right:14px}
  .heroLead{font-size:22px}
}
```

> 手机状态折叠使用 `:not(.expanded)` 选择器：若当前源码的展开类名不同，按源码改选择器但保持**默认折叠/点击展开、aria-expanded 同步、不改变 JS 状态机**。现有 `.statusToggle` 的 CSS 需要与新 grid/flex 的 `44px` 和 `order` 对齐；不要漏掉 `#chipMock` 的 `hidden` 逻辑。`#btnTheme/#btnSettings` 用 `font-size:0` 隐藏文字时，必须保证内联 SVG 固定宽高、`aria-label`/文本节点仍存在；若不稳，改成视觉隐藏文字 span，不能把按钮整个隐藏。

### 390×844 首屏高度预算（硬验收）

| 分段 | 高度（CSS px，允许字体回退误差） | 说明 |
| --- | --- | --- |
| 顶部深蓝栏 `header.topbar` | ≤ **116** | 上内距 10 + brand/actions 行 44 + 行间 8 + 折叠状态条 46 + 下内距 8 = 116；不含浏览器 chrome；展开态不算 |
| 纸页外间隙 | 8 | 底部/左右各 8；顶由 topbar 下内距承担；纸页圆角 24 |
| 纸页 `main` | ≈ **720** | 844 − topbar 116 − bottom 8 = 720；flex 填满不写死 |
| 输入坞 + foot `composer` | ≈ **140** | composer padding top8 + 输入卡约 97（边框2 + 上12 + textarea 27.2 + gap4 + bar44 + 下8）+ foot 上距6 + foot 行高18 + 底安全区 10 = 139.2 |
| 日志可见 `#log` | ≈ **580** | 720 − 140 = 580；上内距 12、下内距 8 后有效内容高 ≈560 |
| 欢迎内容目标 `welcome` | **≤ 460** | log 顶 padding 12 + 内容 460 = 472，离日志底(580)仍有约 108px 余量；第 5 条例句 desc 底边必须 ≤ composer 顶 − 8 |
| 欢迎内容实际分项 | ≈ **441** | top padding 12 + heroLead 33.6（一行）+ 上距约 6 + heroSub 44.6（最多两行）+ intro 底距 14 + 1px 发丝线 + sugTitle 上距 14 + 18.2 + 下距 6 + 5×54 + 4×6 gaps ≈ 441；单行副句时更矮 |

- **首屏 5/5 判定**：390×844、默认状态折叠、无对话内容、无 `has-jump`、五条真实示例完整渲染。以 `getBoundingClientRect()` 测量：每条 `.suggestion` 的 `top ≥ log.top`、最后一条 `bottom ≤ composer.getBoundingClientRect().top - 8`、每条 label 与 desc 均未被裁切/重叠、`scrollTop===0` 时五条都可见（不依赖滚动或隐藏 desc）。任何一条被输入坞遮住、被纸页圆角/overflow裁掉或被 `overflow:hidden` 截断都算失败。
- **320 宽/375 宽**：保持无横向溢出；示例允许 desc 两行、卡片自然增高，不强求 5/5 首屏，但必须可滚到全部可见、最后一行不被输入坞遮挡（`#log` padding-bottom 足够）。
- **运动/安全区**：上面预算在 reduced-motion 相同（无布局位移）；真实设备 `env(safe-area-inset-bottom)` 可能增 0–34px，测试以 Playwright 390×844 viewport（safe-area=0）为硬门，真机增高时仍不能遮挡输入控件；底 padding 使用 `max()` 而非写死。

## Do's and Don'ts

### Do

- **Do** 保留深蓝桌垫 + 暖纸大圆角纸页 + 奶油 New + IKB 发送的层级；保留左上精确 Milk-only DOM、全部真实数据签章、验算纸与诚实的工具状态。
- **Do** 在 JS 呈现层只追加 `data-col` / `data-ledger="score"` 这类展示属性，所有数值、文本、工具结果、评级字母与原有函数原样使用；识别不满足就回退普通表格。
- **Do** 把 UI 文字交给 sans、正文与曲名交给 serif、大数字/评级交给 Bahnschrift/DIN 风系统数字栈；全部 system/local 字体，零外网请求。
- **Do** 为每个控件写全 default / hover(仅 hover:hover) / focus-visible / active / disabled / loading 或出错状态；为工具写全 run/ok/fail/恢复失败与时长；按钮、输入、选择、开关、复制、重试、toBottom 至少 44px。
- **Do** 实测对比度、边界几何、字体回退与滚动容器；实测前不写“已达标”；验证要覆盖亮/暗主题、1440×900 与 390×844、reduced motion。
- **Do** 保持 1px–2px 发丝线、克制留白与圆角家族；让难度色只出现在真实 `td.has-diff` 签上，评价章只在达成率有真实评级时出现；删掉一切装饰性英文眉题/编号。
- **Do** 让手机 reading 状态保持 `.foot` 信任句；任何错误/部分完成/恢复提示都同时有可读文本与 ARIA，失败原因完整显示。

### Don't

- **Don't** 保留或新增 `.composerTag`、`.deskHead`、`.body::before` 眉题、欢迎 `01–05`/小方块/自述 meta/箭头、工具胶囊或菱形点、代码栏 IKB 实底、主区竖账线；不要用“编辑风”“杂志感”重新包装它们。
- **Don't** 把纸页外做成白色页面、把暗色做成纯黑霓虹/紫色渐变/玻璃模糊；不要把奶油色铺满整个应用（它只给 New），不要给新按钮/标签加第三第四种蓝色，不要给正文加渐变字、阴影、发光、装饰大字。
- **Don't** 给非交互表格行、只读脚注加 hover/cursor:pointer/假 active；不要把只读工具脚注强撑成胶囊按钮；不要删掉失败原因、把失败画成成功色、或把“部分完成”写成“完成”。
- **Don't** 修改 `RANK_FLOORS`、达成率 50–101 范围、难度五色原始 hex、评级章 title 模板、SSS/SSS+ 实底规则、原测试锁定字面量；不要前端重算分数/达成率/差额或补造 AP/DX/排名/推分进度。
- **Don't** 把评级章做小到 11px、给每行随机旋转、改成圆形、用低对比白字放在黄/粉/亮绿上、或把难度色画到欢迎页/按钮/进度条上。
- **Don't** 在暗色里直接把亮色反相；不要降低 placeholder/foot/错误正文到 4.5:1 以下；不要为了美观把真实信息缩小到 12px 以下或隐藏手机信任句。
- **Don't** 新增加载骨架/假进度条/假清单/假数据表/B50 可视化/成功动画；不要为了动效延迟真实状态、阻塞交互、或忽略 `prefers-reduced-motion`。
- **Don't** 改后端/API/SSE、工具名、sessionStorage/localStorage 键或 schema、JS 文本/错误映射、原生 confirm 文案、复制/重试语义；不要新增依赖/构建/外部请求；不要改测试期望来制造绿色。

## Iteration Guide

1. **顺序**：先落 token 与壳层（桌垫/纸页/rail 状态卡/New 奶油）→ 欢迎文案与 5 条无编号示例 → 消息/输入坞 → 表格与签章 → 工具脚注/代码/验算 → 错误/恢复/手机与暗色 → 动效与 reduced-motion → QA。每阶段可截图自查，但不要边写边发明新组件/新数据解析。
2. **先保基线**：改前保留原 `index.html` 备份（`reports/redesign-20261229/backup/`），跑 687 pytest + ruff + 58+21 浏览器检查记录基线。P0 是单文件 `index.html` 的 CSS/少量展示 JS；不改 domain/tools/tests 原意。
3. **只加不改锁定字面量**：`flushTable` 里保留原 `diff/rank/tdClass/title` 四行与 `renderMarkdown(bot.raw)` 完全一致的文本；新增 `columnKind`/`kinds`/`data-col`/`data-ledger` 放在旁边；`td.diff-*` 原四条声明保留，另写 `--diff-ink`；`RANK_FLOORS` 与 50–101 检查原样；不改 `TOOL_LABELS`、工具状态类名 `.run/.ok/.fail`、`.toolState` 文案与 `finishTerminal` 逻辑。
4. **更新既有 QA 的唯一允许范围**：check 11 的 `rowsDisplay.every(d => d === 'block')` 与新的手机 `tr{display:grid}` 账行冲突。实现/验证成员应把它改为等价的断言集合（新账行计算 display 为 `grid`、三个 td 布局与完整卡片可见、无横向溢出、仍能恢复 part 状态/工具原因），同时保留其原意；不可跳过 check 11、不可只改期望假通过。若该表识别失败/无 score+rate 列，则回退 block 布局的断言不变。
5. **新增验收脚本（建议）**：`scripts/webui_aesthetic_check.cjs` 或并入现有检查，至少测：(a) 1440×900 表格/消息/纸面几何与右对齐/字号/字重/对比；(b) 390×844 五条示例 5/5 完整位于 composer 之上−8；(c) 390×844 三行账行的 grid、顺序、高度、数量/裁切、Rating/达成率/章字号、无横滚；(d) 无装饰文字 `.composerTag/.deskHead/.sugNo/.sugMeta/.sugArrow/body::before`，无实心 IKB codeBar/胶囊工具，非交互行 hover 背景透明；(e) 亮/暗主题实际颜色对比与印章/难度签；(f) reduced-motion 下动画关闭但静态状态可见；(g) 文件模式、error/retry、部分完成、恢复、Mock/settings/new chat 回归全绿。以上为验收计划，不代表已经实现或通过。
6. **未知数据/缺 fixture 的规则**：遇到无法确认真实结构的 `practice_catalog`/`b50_summary` 输出，不解析、不渲染新组件；保留原 Markdown 与表格。若未来（P1）再开，先取真实 fixture 与工具契约、写 gating 失败回退测试，再动 UI。
7. **改动优先级**：P0 未全绿前不碰 K6–K8；不引入 Undo/持久化练习清单（P1/P2）。每一处新增识别属性必须带普通表格负例测试（只有 score 无 rate、只有 rate 无 score、未知表头、长列、空表）。
8. **完成汇报**：命令、退出码、测试数字、截图路径、实测几何/对比与剩项一并交评审；任何靠临时放宽阈值只有绿色而实际不达标的，一律记为未完成。

## Anti-AI-Flavor Acceptance（反 AI 味验收清单）

> 这是实现/评审的硬清单。每一项需在源码/渲染实测中留证；“设计已写明”不等于“已通过”。

| # | 检查 | 实测口径 / 通过条件 |
| --- | --- | --- |
| A1 | 装饰编辑文本清零 | 源码/渲染查询 `.composerTag,.deskHead,.body::before,.sugNo,.sugMeta,.sugArrow` 不存在/无内容；`body::before, body::after` 不生成眉题；没有 `Ask a question / 提问`, `Question / 问`, `Answer / 答`；品牌位仅 Milk（无副标、svg、装饰元素，精确 DOM）。 |
| A2 | 首页去广告、去目录 | `.heroLead` 为自然单句（建议「今天，想算哪一首？」），hero 无排比/营销术语；五个示例按钮无编号/小方块/meta/箭头；label/desc 为真实功能短语；点击只填入可编辑 input、不写会话不发请求（沿用 QA）。 |
| A3 | 手机首屏 5/5 | 390×844 默认折叠、空会话：5 条 `.suggestion` 的 label+desc 都完整在 log 可见区且第 5 条 bottom ≤ `.composer` top − 8；log 可滚动但初始 scrollTop=0；无元素遮盖。 |
| A4 | 壳层与几何 | 宽桌面 1440×900：桌垫深蓝，纸页暖底 + 圆角 24–28（实测 26），主区无竖账线（`background-image:none`）；纸页外边间隙可见；rail 状态卡圆角16、合成色约 `#1b2f4b`；New 奶油 `#f6e7c8` 实底墨蓝字；主题/设置低权次级；左上 brand 是唯一顶栏品牌。 |
| A5 | 真实表格桌面 | 1440×900 已识别成绩表 `width=getBoundingClientRect` 在 **760–780**（目标 780），且≥ .body 的 97%；消息列居中不左贴；无横向文档溢出；数字列 computed `text-align:right` 且 `font-variant-numeric: tabular-nums`；Rating computed `font-size≥16px`（目标18）、`font-weight≥700`、≥紧邻数字 1.15×；曲名 serif，UI 表头 sans；`font-family` 不含 mono。 |
| A6 | 签章真实且有识别度 | 难度签只在真实 `td.has-diff`（签底色/文字对比≥4.5；五色保持真实 hex；MASTER 用黑字）；评级章仅真实达成率查表产生（SSS/SSS+ 实底，其余透明描边），computed `font-size≥12px`（目标12–12.5），小矩形微旋转 -2° 一致无碰撞；暗色章实底对比≥8；无签章的普通/未知表格不出现假章/假色。 |
| A7 | 手机成绩账行 | 375 或 390×844 同一真实多行成绩场景：已识别表 `tr` computed display 为 grid，至少 3 条完整账行可见（不横滑）；曲名 serif~17/700；难度签 + 定数小指标；Rating 为最大数字（≥26/700，仍≥16）；达成率+评级第二组大数字；每卡目标高约 103–110，较旧卡片行高下降≥20%或文档留证；多余列落到下方、任意列数/长文本不溢出。 |
| A8 | 工具与代码去装饰 | 工具 `.tool` computed `border-top/right/bottom/left-style none`?（或宽度0）、背景透明、无菱形/胶囊、无 hover 变化；状态 `进行中/已完成/未成功` 与 `.toolReason` 完整可见（无 560px 截断/ellipsis，亮暗对比达标），仅真实事件驱动；`.codeBar` 背景透明（非实心 IKB）且文字对比≥4.5；真代码深墨、calc 浅洗蓝纸片 sans 非 dark/mono；无整块代码变蓝。 |
| A9 | 输入坞与信任句 | composerTag 不存在；inputWrap 实测 radius 24–28（26）、surface 浮起、focus-within 有清晰 accent 边+halo（≥3:1 相邻变化）；send/stop 44×44；textarea sans16；无内容标签遮挡卡片；390×844 reading/空状态 `.foot` 可见且对比≥4.5；底部安全区 padding 生效；toBottom 有 48px 预留带不压字。 |
| A10 | 非交互与可访问性 | 普通/成绩表 tbody tr hover 背景透明、cursor 默认；所有交互 target≥44；Tab 顺序与 focus-visible 清晰、圆角匹配；所有正常文本/占位/错误/脚注对比≥4.5；真实信息≥12px；工具/错误/加载状态不止靠颜色；aria-busy/status/dialog/inert/Esc 恢复保持；暗色为墨蓝纸本、不是简单反色，surface 明显分层。 |
| A11 | 动效与 reduced-motion | 无滚动编排/炫光/弹跳；消息入场 220ms 4px 内；状态过渡 140–200ms；`prefers-reduced-motion:reduce` 下入场/循环消失或瞬时，loading 横条/进行中环仍可见，平滑滚动被禁，功能不受影响（含 toast 计时、tool 流转）。 |
| A12 | 契约与自动化 | 全部既有 ID/data-q/SSE/storage keys/错误映射/重试/恢复/新对话行为保持；58+21 浏览器检查（含 check11 合理等价更新）、687 pytest、ruff 全绿；无新增 detect 命中（仅确认的 `cream-palette` 例外）；不增加外部请求/字体/依赖/后端改动；`index.html` 仍单文件可服务，主题与刷新恢复在亮/暗均实测。 |

## Preserved Contracts（实现不得破坏）

- **品牌与源文件**：`miruku/api/static/index.html` 单文件内联 CSS/JS；零外链字体/图标/脚本/图片/CDN；精确 Milk DOM 与 `.brand h1`；不进构建工具。顶部 `<meta name="theme-color">` 跟随明暗 theme 值（`#f2f1ec` / `#071529` 保留）。
- **必需 ID / data-q（保持名称、角色、行为）**：`#statusDock,#chips,#chipSvc,#chipModel,#chipMock,#chipData,#chipVer,#selRegion,#statusToggle,#btnNew,#btnTheme,#btnSettings,#settingsScrim,#settings,#settingsTitle,#btnCloseSettings,#tokenInput,#mockToggle,#log,#welcome,#suggestions,#messages,#toBottom,#input,#inputHint,#charCount,#clearInput,#stop,#send,#sessionHint,#toast,#srStatus`，以及跳过链接 `href="#input"`。五条示例按钮的 `data-q` 原文与点击只填入行为不改；四个地区 option 的 value（cn/jp/intl/usa/all）与现有中文标签不改；主题按钮 `icoMoon/icoSun` 切换逻辑不改。
- **Theme**：`THEME_KEY='miruku.theme'`（local）；`document.documentElement.dataset.theme`（html[data-theme]）为 light 默认 / dark；不要另设 `data-bs-theme` 或迁移存储键。颜色变量名沿用/新增均可，但 JS 读取的 key/属性不变。
- **Storage**：`miruku.draft` localStorage（160ms 防抖，最多 4000 字）；`miruku.apiToken` sessionStorage；`miruku.mock`、`miruku.region`、`miruku.theme` local；`miruku.conversation` sessionStorage JSON `{v:1,session,messages}`。不要改 v/字段/白名单逻辑；未知/损坏存储必须 continue fallback 原安全逻辑。恢复时 streaming→不完整错误、run 工具→未成功+刷新原因、XSS 安全重建保持。
- **API/SSE**：`GET /health`（ok, model, mock, llm_key_present, llm_last_error{kind}, songs, sheets；10s 轮询/错误 5→30s 退避/可见性刷新）；`GET /version`（app_version, region_version, data_version, data_snapshot）；`POST /chat/stream` `{message, session_id, region, mock}` + 可选 `X-API-Token`，解析 SSE `tool_start{name}`、`tool_end{name,ok,reason|detail|hint,retryable}`、`message{text}`、`done{steps}`、`error{code,hint|error,retryable}`；401/403 由错误动作「填写访问口令」打开设置；`POST /session/reset` `{session_id: previous}`。不改 HTTP 超时 120s、MAX_MESSAGES120、MAX_INPUT4000、重试/停止/异常映射语义。
- **渲染锁定**：所有原始 Markdown 单元格文本、表格/代码/链接渲染、inline XSS 转义、raw 保存与白名单重建保持；`difficultyClass` 映射与 `achievementRank` 范围/正则、`RANK_FLOORS` 14 档、`title="达成率 ${esc(text)} 对应评级 ${rank}"`、`is-top` 仅 SSS/SSS+；`looksLikeArithmetic` 与 `代码`/`验算 / 代入` 标签不改。新增 `data-col` 必须只读取表头、只输出属性，不能读取/改写数值或替换已有 `data-role`/`.cellLabel`/`.cellValue` 文本结构。
- **工具与状态**：`TOOL_LABELS` 16 映射、未知→查询资料、`TOOL_FALLBACK`、`.tool.run|ok|fail[data-name]`、`.toolName/.toolState/.toolReason`、`进行中/已完成/未成功` 文本、失败原因来自服务端 `reason||detail||hint||fallback`（仍最多 320 字符，源文本截断是协议/JS既有行为；UI 不再二次截断显示）；`.finishHint`（完成/部分完成 · 耗时 · 步数 · 未成功步数）、`.retryWhole` 重试这条、`.act` 复制、`.meta` 时间均保留；错误标题/说明/重试/口令按钮使用既有 JS 分支与白名单。不新增假进度/假工具名。
- **交互**：Enter 无 Shift/IME composing 时发送、Shift+Enter 换行、Esc 优先关设置否则停止；清空按钮清输入与草稿并聚焦；示例填空不发送且焦点到末尾；输入框 autosize 170px 上限、3900 字警示、MAX 4000；设置真 modal（focus trap、Tab、Esc、inert topbar/main、关闭还原焦点）；新对话原生 confirm 原文不改；toBottom 只在 nearBottom 逻辑之外显示且 `.has-jump` 不遮字；文件模式禁用输入/示例并显示服务启动卡；Mobile 状态 toggle 的 `aria-expanded`/`aria-controls` 与可见性同步。
- **测试保护字面量**：`tests/unit/test_index_static.py` 锁定的 Milk DOM、四条原始 `td.diff-*{--diff-paper:…}`、`RANK_FLOORS` 两行、`if (!Number.isFinite(value) || value < 50 || value > 101) return '';`、diff/rank 正则两行、`const tdClass = diff ? \` class="has-diff ${diff}"\` : '';`、stamp title、`renderMarkdown(bot.raw)`、storage get/set、retryFrom、SSE 映射、HTTP 错误体解析、unloading、白名单设置动作、errTitle、无 done 兜底等原有测试通过。实现时用 grep 逐条核对，不确定的先读测试而不是猜。

## Known Gaps

- **本规范是 P0 设计，不是实现完成证明。** 本轮尚未写产品代码；58+21 浏览器、687 pytest、ruff、detect 与截图复测需在实现后由验证成员执行并留证。审计数字为基线。
- **K6 推分标尺、K7 练习处方笺、K8 B15/B35 双账页不在本轮**。`practice_catalog` 的 golden 文本与当前 domain 文案存在句式差异（如 `需 +1000` 与 `需要提升 ...`），且实际模型转述可变；`b50_summary` 暂无稳定 Markdown fixture。没有可靠 gating 前不得硬解析、画进度条、重排分数或假造账本；P1 需先取真实 fixture 与回退测试。
- **QA check 11 的 display 断言需等价更新**：旧脚本要求手机表 `tr display==='block'`，P0 账行改为 `grid` 是有意设计。实现/验证需改断言而不是绕过；若未完成此更新，不能宣称全部浏览器检查通过。新增几何断言（5/5 首屏、3 行可见、多列不溢出等）目前是验收计划，未落成脚本。
- **“至少 3 条完整账行可见”依赖真实测试场景行数**：若给定 fixture 只有 2 行，应换用有 ≥3 行的真实表用例或如实标未测，不得复制/伪造数据凑行。手机行高 103–110 为估算目标，以实际字体与长曲名复测为准；内容完整优先于写死高度。
- **字体为系统栈**：Bahnschrift/DIN 在不同 OS 可能缺失并回退到 sans/condensed；Noto Serif SC 未安装时回退到宋体/Georgia，字形度量变化可能影响高度预算。必须用目标验证机（Windows 本机）实际截图/几何检查；不下载外网字体。若回退后高度变松，优先调间距/文案折叠，不把 desc 降到 12px 以下或隐藏真实信息。
- **暗色与对比度**：表中对比为设计 token 静态计算；暗色半透明错误底/状态卡合成、`button-hover` 4.65 的临界值、`MASTER` 纯黑字在紫底等仍需 computed/截图复核。`--bad` 底 + `--surface` 文字的 hover 状态亮/暗两端须实测，如不足 4.5 改回透明底/深色字轮廓方案，不能保留不确定的“亮 6.4x”假设。
- **移动端真实浏览器**：`100dvh`、`env(safe-area-inset-bottom)`、软键盘弹起、PWA/横屏、iOS 自动缩放与字体加载不在自动基线内（现有 QA 为 Playwright 模拟）。本规范给方向，需真机或额外测试确认；横屏/极矮视口（<560px 高）允许隐藏 `#sessionHint` 并用滚动访问例句，但默认 390×844 必须 5/5。`@media(max-height:640px)` 的极矮降级尚未写自动化。
- **设置面板、历史/Undo、持久化练习清单**：本轮只做 P0 视觉/结构（面板圆角/标题 sans/输入 focus 等），不新增保存跨会话、撤销新对话、已练勾选或用户偏好扩展；现有原生 confirm 保留。若未来做 Undo/持久化，另立需求、存储 schema 与测试，不能偷偷加入。
- **无障碍完整审计**：规范覆盖对比、44px、键盘、focus、aria 状态与 reduced-motion；未做全量屏幕阅读器（NVDA/VoiceOver）手测。现有 `srStatus`、dialog focus trap 等实现细节保留为主，最终应由具备工具/人工条件的评审验证，本文不宣称已完成无障碍认证。
- **参考来源只做取舍**：claude/linear.app/todoist 的原始 DESIGN.md 在审计时抓取因网络策略失败，本规范依据审计已整理的借/不借对照与通用设计原则，不复制其品牌素材、字体文件或未核实的具体 token；不作为外部依赖。

## 精修增补（v1.1，2026-12-29 09:00）

这一轮不重做骨架、不改标题/副句/品牌位/数据语义，只把第一版实现中仍显「模板组件」或状态粗糙的六类资产做到位。亮暗主题共用同一结构；全部改动仍收敛在单文件 `miruku/api/static/index.html`。

### 1. 欢迎页五条例句：从「五个堆叠胶囊」到「一张目录纸卡」

- 覆盖旧规格中各自圆角/阴影的例句卡。`#suggestions` 是一张 `--surface` 纸卡：`gap:0`、`border:1px solid var(--rule)`、`border-radius:18px`、`box-shadow:var(--shadow-note)`、`overflow:hidden`；五个 `button[data-q]` 是卡内的无框行（`border:0; border-radius:0; background:transparent; box-shadow:none; min-height:59px`），相邻行用 `button + button::before` 的 1px 发丝线分隔，不再有卡片叠卡片的漂浮感。
- 桌面每行右侧用 `button::after { content:"填入" }` 显示真实去向，栏题右侧 `.sugHint` 写「点一下，填入输入框再改」；`hover` 仅在 `(hover:hover)` 下给整行 `--accent-wash`、字色 `--text`、提示字微右移 2px；`active` 用 `--accent-soft`；`focus-visible` 是内缩 3px 的 2px `--focus` 环、14px 圆角。手机 ≤720 隐藏「填入」与提示，只留发丝分隔，避免挤压例句；五条仍是真实、可编辑、不直接发送的 `data-q`。
- 标题、副句、栏目名保持最终文案：`.heroLead` =「查定数、算 Rating、找练习曲、看情报。」，`.heroSub` =「把曲名、定数或现在的 Rating 告诉我。」，`.sugTitle` =「可以这样问」。不恢复眉题、编号、箭头或竖网格。

### 2. 手机成绩账行：去掉左缘色条，用整圈微染表达难度

- 覆盖 v1.0 的「卡片左侧着色难度条」。难度签本身已在卡内承担识别，不需要在圆角盒一侧再贴一条色带。手机 `table.md[data-ledger="score"] tbody tr` 保持 10px 行间距、`--surface` 底、`--radius-card`(16px)、`--shadow-note`，边框改为 `var(--rule)`，再按真实 `td.diff-*` 类派生整圈边框微染：`tr:has(td.diff-basic|advanced|expert|master|remaster){border-color:color-mix(in srgb, var(--diff-*) 44%, var(--rule))}`；不改变任何难度 token、签内文字或评级逻辑。
- 卡内仍为 4 列 grid 三行：第 1 行曲名 + 右侧 Rating，第 2 行难度签 + 定数，第 3 行达成率 + 评级章。曲名 hero 用衬线，Rating 28px、达成率 19px 用数值字体右对齐；真实评级章 12px/700，SSS/SSS+ 实底、其余描边。长曲名优先换行完整显示，不省略号、不撞 Rating。

### 3. 核对脚注：状态图标改为内建 SVG，失败原因成为安静的内嵌提示

- `.tool.ok` / `.tool.fail` 的 `✓`/`×` 字符号改为函数 `setToolIcon(p, status)` 插入的 14px `svg.toolIco`（`viewBox="0 0 16 16"`、`aria-hidden="true"`、`focusable="false"`、只有一条 `<path>`，`stroke:currentColor`；成功 `--ok`、失败 `--bad`）。`run` 仍保留呼吸圆点，图标仅表示真实工具事件，工具行仍不可点、无 hover。
- 失败原因 `.toolReason` 不再是左侧 2px 红竖线 + 透明底；改为 `border:1px solid var(--bad-rule)`、`background:var(--bad-wash)`、`border-radius:10px`、`padding:8px 12px`，前面用一个 6px 的 `--bad` 圆点作提示符。颜色仍为 `--bad-deep`、12.5px/1.65、完整显示可选中、最多 320 字符仍由服务端/既有 JS 决定。手机保留完整原因并可自然折行。

### 4. 未识别宽表：在纸页内横滑，首列粘滞；窄屏仍回退竖排字段卡

- 仅对「非成绩表、列数 ≥6、且当前不是窄屏」的未知 Markdown 表生效：`const isWide = !isScoreLedger && headers.length >= 6 && !isNarrow();`。桌面输出 `.tableRegion > .tableScroll.is-wide[tabindex="0"][role="region"][aria-label="宽表格，可左右滑动查看全部 N 列"] > table.md.md-wide` 加 `.tableHint`「↔ 共 N 列，可左右滑动查看」。
- 桌面 CSS：滚动壳 `overflow-x:auto; overflow-y:hidden; overscroll-behavior-x:contain; border:1px solid var(--rule); border-radius:var(--radius-card); background:var(--surface); box-shadow:var(--shadow-note)`；表 `min-width:calc(var(--table-cols,6) * 138px)`（8 列约 1104px，而滚动视窗约 665px）、无外框圆角阴影；`th/td` 13px/1.65、间距 `11px 14px`；`[data-role="metric"]` 右对齐、数值字体、不折行；`[data-role="compact"]` 设 `white-space:nowrap; word-break:keep-all`，让「2026-12-24」「02:59」「舞萌DX 2026」等原子值保持完整；`[data-role="detail"]` 允许任意长文本换行。首列 `position:sticky; left:0; z-index:1`，`min-width:176px; max-width:236px`，表头底 `--paper-2`、表体底 `--surface`，右侧 `box-shadow:1px 0 0 var(--rule)` 压住滚过的内容；不把未知表伪装成成绩账行，不猜列义。
- 跨过 720px 断点时 `syncWideTables()` 同步 DOM：桌面→手机撤掉 `.tableScroll`/`.tableRegion`、移除 `.md-wide` 与行内 `--table-cols`，原表直接回到手机未知表的竖排 `id/value` 回退，不留下不可滚却可聚焦的假 region；手机→桌面重新包壳、恢复 `tabindex=0`/`role`/`aria-label` 与提示。`narrowQuery` 的 change 监听同时调用 `syncPlaceholder()` 与 `syncWideTables()`。
- 手机 CSS 不再渲染宽表滚动壳；普通未知表仍是 `display:block` 的字段卡（`tbody tr display:block`、标签 + 值两列），成绩表仍是 grid 账行，各走各的语义。

### 5. 手机操作与状态：少两个歧义箭头，底栏动作成组

- **状态展开键**：`#statusToggle` 不再只有孤立 chevron；折叠时可见文字「状态」+ 14px 下箭头（`aria-label="展开全部状态"`，仍 44×44 热区），展开时文字变「收起」、箭头旋转 180°，与新 `aria-expanded` 同步。它与紧邻的地区下拉「国服⌄」靠文字明确区分，不改 `#selRegion` 与 `#chipMock` 逻辑。
- **部分完成底栏**：`.msg.bot .meta` 生成/样式上把信息与动作分组，`.finishHint.partial` 是信息行，`.metaActions` 是同一行右对齐的动作组（`display:inline-flex; gap:0; margin-left:auto` 或等效 grid/flex），`重试这条` 与 `复制` 两个 ≥44px 控件并排，不再让「复制」被挤到左边单独一行。普通完成态、失败态与用户消息的元信息布局不变。

### 6. 视口边缘：滚动渐隐、跳转按钮与设置开关

- **手机日志下缘**：仅当 `.log.can-jump`（输入坞已预留跳转位）时，给 `#log` 下缘 22px `mask-image:linear-gradient(to bottom,#000 calc(100% - 22px),transparent 100%)`，让第五张成绩卡在输入坞上方自然淡出，不再出现半个字被硬切；不遮内容，滚到底或用户手动向下离开跳转区后 `can-jump` 移除、渐隐消失。`#log` 布局与 `toBottom` 不被 mask 改变。
- **回到底部按钮**：桌面 `.composer.has-jump` 预留 54px、`toBottom` 高 44px 放右上空带；手机预留 52px、`right:14px; top:4px`；按钮与日志底之间留 2–4px 呼吸间隙。只在 `can-jump` 时显示，位置仍由既有 `show` 逻辑控制，不侵入卡片/数值/评级章。
- **设置里的 Mock 开关**：`#mockToggle` 尺寸仍 44×26、旋钮 18px，关闭态轨道保持 `--paper-2`，但边线改为 `1.5px solid var(--text-3)`（亮 `#56657a`、暗 `#9bacc4`，对纸卡实算约 5.68:1 / 6.81:1），旋钮加 `0 0 0 1px var(--text-3)` 的描环 + 轻阴影；可选 2.5px `--text-3` 换 `--paper-2`。Chromium 1× 可能把 1.5px 取整为 1px，实测对比仍 ≥5.68:1。选中态仍为 IKB 底/纸白钮与 `aria-checked` 语义，不改尺寸与结构。输入框聚焦保持 1px IKB 边 + 3px `--focus-halo` 软光环。

### 7. 精修的不变量

- 标题、副句、Milk-only、五条 `data-q` 示例、纸本靛蓝 token、真实难度色/评级章阈值、表格 `data-col`/`data-ledger`/`data-role` 与单元格文本、工具 16 映射与错误重试、SSE 协议、设置/口令/Mock/明暗切换均不改。
- 触控目标 ≥44px：新增矢量图标是 `aria-hidden` 纯装饰，不新增交互；已有的 `statusToggle`/`metaActions` 按钮/「回到底部」/开关/发送保持 ≥44px。对比度：新增边界色、失败提示浅底、关闭态开关描边与所有正文在亮暗两端都过 4.5:1，状态图标/关闭开关边线过非文本 3:1。`prefers-reduced-motion` 下所有新增过渡/动画同样归零。
- 验收：独立复验见 QA.md §12（`design_visual_check` 130/130、`webui_conversation_check` 58/58、`webui_check` 21/21、pytest 695、ruff、真实 8000 服务 13/13）。

---

## 终版增补（v1.2 · 标注整改，2026-12-29 09:55）

> 本节覆盖前文与 v1.1 中所有冲突的几何、节点与验收数字；是当前交付的唯一终版口径。产品源码 `miruku/api/static/index.html`，**172,991 bytes / 3,103 行 / SHA-256 `ee1f778932e51d205a61a85a0e73b054a8fe75840d19c3fed2c8a85a5015f104`**。标注整改前的 v1.1 备份是 `reports/redesign-20261229/backup/cleanup-20261229-0920/index.before.html`（184,862 bytes，`2b75aa14…`）；更早的 v1.0 原稿在 `backup/index.before.html`，回滚标题后、第二轮精修前在 `backup/polish-20261229/index.before.html`（`935afdee…`）。

### 1. 左侧只留品牌与底部操作

- 删除 `.statusDock` 的 DOM、CSS 与运行时轮询绑定，桌面与平板不再渲染「系统状态」卡、状态标签、模型/数据/版本行或折叠条；地区、口令、Mock 开关全部只在「设置」里。`/health` 仅保留初始化与 Mock 同步所需的一次读取，不再为已删除的节点轮询。
- `.rail{padding:28px 22px 50px}`；`.brand` 仍是唯一且纯文本的 `<h1>Milk</h1>`。桌面宽屏（>1200）侧栏是纵向 flex：品牌在上，`.actions{margin-top:auto;padding-top:22px}` 贴底；操作按钮可见几何与输入坞严格同沿：
  - 「新对话」`top 753 / bottom 801 / left 22 / right 278`；输入坞 `top 753 / bottom 850 / left 348 / right 1380` → **上沿同高**。
  - 次级按钮行 `top 806 / bottom 850 / left 22 / right 146` → **下沿与输入坞同高**，列间距 8px。`live_8000_check.cjs` 实测断言这三组 rect。
- 平板/手机（≤1200）不再有第二行状态条。`.topbar` 为单行 grid：`brand . actions`，`padding:10px 16px`（≤720 为 `10px 18px`，`gap:10px 8px`）。手机 390×844 实测 `.topbar` 高 64px（≤66），`main` 顶边落在 y=72，较旧版（顶栏 98、纸页 y=106）多还出 34px 给对话内容；「新对话 / 明暗 / 设置」三个按钮都在首行且热区≥44px。
- 品牌左距：桌面 22px、手机 18px，与 v1.1 一致；品牌内无图形、副标题、眉题。

### 2. 五条例句是一张可点的「目录纸卡」

- 去掉 `.suggestionHead`、`.sugTitle`、右侧「五条示例 · 可编辑后发送」、整个栏题与说明「可以这样问 / 点一下，填入输入框再改」、所有 `01–05` 序号、右上斜箭头、每行独立圆角与阴影。欢迎区在标题分隔线下直接呈现五项。桌面每行右端保留由 CSS `button::after{content:"填入"}` 生成的去向提示（它属于行内可点按钮，不是额外按钮；手机隐藏）；它是唯一保留的行尾文字，没有额外操作小字。
- `.suggestions` 是一张纸卡：`display:flex;flex-direction:column;gap:0;margin-top:16px;border:1px solid var(--rule);border-radius:18px;background:var(--surface);box-shadow:var(--shadow-note);overflow:hidden`；桌面按钮 `display:flex;align-items:center;gap:14px;width:100%;min-height:59px;margin:0;padding:10px 18px 10px 20px;border:0;border-radius:0;background:transparent;box-shadow:none`。相邻行以 `button + button::before` 的 1px `--rule` 发丝线分隔（左右内缩 20/18px）；`hover` 仅 `(hover:hover)` 整行 `--accent-wash` 且「填入」微右移 2px，`active` 用 `--accent-soft`，`focus-visible` 为内缩 2px `--focus` 环。类名 `.sug` / `button` / `data-q` 与点击填入输入框行为不变，仍是 5 个真实问题，不新增假功能。
- 按钮内部 `.sugText`：主标签（查谱面 / 定数反查 / 推分建议 / 算 Rating / 理论上限）15px/700、`--ink`、固定基宽 92px；示例描述 12.5px `--text-2`，桌面单行、手机允许自然换行；右侧 `::after`「填入」12px/600、`--accent-deep`、默认透明度 .68。手机 ≤720 隐藏「填入」，只留问题主标签与示例描述；占位符给一次简短示例，不再重复操作教学。
- 手机 ≤720：`.suggestions{gap:0;margin-top:14px;border-radius:18px}`；按钮 `min-height:54px; padding:7px 12px; gap:0; border-radius:0`，目录卡宽 338px（纸页内 18px pad），无横溢、无编号、无箭头；hover/active 仅整行 `background:var(--accent-wash)`，触屏只保留 `:active`，无假 hover。

### 3. 成绩表与手机账行：去掉左缘色条

- 成绩表逻辑（真实难度列决定 `td.diff-*`、达成率决定 `rankStamp` 及 SSS/SSS+ 实底）完全不动。桌面 5 条账行表宽 780px，评分/达成率/定数/单曲 Rating 数字等宽右对齐，表头无多余小字。
- 手机 `.md[data-ledger] tr` 仍是 `display:grid` 的两列指标账卡（曲名首行 hero，评级大数字在右，难度签/定数与达成率/评级章分列）。**左缘彩色难度线已删除**（不再用 `.md[data-ledger] tr::before` 或 border-left 做装饰条）；改为整圈 1.5px 低饱和难度微染边框：`tbody tr:has(td.diff-master){border-color:color-mix(in srgb,var(--diff-master) 44%,var(--rule))}` 等五条，只做容器边界，不抢内容。难度签仍由真实列决定，手机评级章 12px/700、对比度边界实测通过。
- 手机日志滚动区：`.composer` 为输入坞预留底部净空；`#log.can-jump` 时下缘加 22px `mask-image:linear-gradient(to bottom,#000 calc(100% - 22px),transparent 100%)`，第五张卡在坞上方自然淡出，不裁字；滚到底移除 `can-jump` 后 mask 消失。跳转按钮 `.composer.has-jump{padding-top:52px}`，与卡片/数值仍不相交。

### 4. 工具脚注、失败原因与动作分组

- 工具清单去掉 `✓ / × / ·` 字符号，改为内联 14px `svg.toolIco` 单路径（`aria-hidden=true`），16 个状态/工具映射不变；完成对勾用 `--ok`、未成功叉用 `--bad`、运行中保留 `--accent` 呼吸环，同时保留文字，不只靠颜色。历史记录只记录受控图标名，不把 SVG 当任意 HTML 注入。
- 失败原因块：保留完整原因文字与 `role=note`，外观由左侧细竖线改为紧凑提示块——`background:var(--bad-wash); border:1px solid color-mix(in srgb,var(--bad) 36%,var(--rule)); border-radius:10px; padding:8px 11px 8px 12px; color:var(--text); font:12.5px/1.55 sans;` 前置 6px 圆点（`--bad`）。不是折叠，不截断，不弱化。
- 元信息动作组：`metaActions(meta)` 统一生成「重试这条」（仅失败/部分完成）与「复制」。普通完成态与桌面保持一行；手机部分完成态 `.msg.bot .meta{display:flex;flex-wrap:wrap}`、`.metaActions{margin-left:auto;display:inline-flex;align-items:center;gap:8px;flex:0 0 auto}`；时间/状态/耗时信息在前，动作组整体换到下一行并右对齐，重试与复制并排，不把复制单独掉到左侧。按钮高≥44px；复制在有 JS 时显示为按钮，无 JS 时仍是原生 `<button>` 可用。
- 代码卡：`codeBar` 不再是实心 IKB，改为深蓝 `--ink` 上透明发丝栏，正文与标题同卡；复制按钮 14px、触控≥44px。暗色代码卡仍比纸面更深以保持层级。

### 5. 未知宽表的保底，不改成绩表语义

- 仅当表**不是成绩表**（`isScoreLedger=false`）、**列数 ≥6**、且视口**不是手机≤720** 三项同时成立，才加横滑壳；`isWide = !isScoreLedger && headers.length >= 6 && !isNarrow()`。识别出来的成绩表一律仍是 780px 账表，手机未知表仍是 id/value 竖排卡，不生成 tabindex、不可横滑、不伪造成绩列。
- 桌面（`@media (min-width:721px)`）外层 `.tableRegion > .tableScroll.is-wide`：`overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain;border:1px solid var(--rule);border-radius:var(--radius-card);background:var(--surface);box-shadow:var(--shadow-note);scrollbar-width:thin`，`tabindex="0"`、`role="region"`、`aria-label` 明示列数与左右方向键滚动；内表 `table.md.md-wide{width:100%;min-width:calc(var(--table-cols,6) * 138px);max-width:none;border:0;border-radius:0;box-shadow:none;overflow:visible;table-layout:auto}`。8 列表实测可用滚轮/Shift+滚轮/触摸/方向键横滑，右端备注、BPM、时长完整可读。
- 粘滞首列：宽表 `th:first-child, td:first-child{position:sticky; left:0; z-index:1; background:var(--surface)}`，滑到最右首列仍在视口；表头首列继承表头底，行内首列继承纸面底。原子列（版本号如「舞萌 DX 2026」「2026-12-24」「02:59」）使用 `white-space:nowrap`，不再被拆成逐字竖排；长文本列允许换行但保留全文，不省略号截断。下方出现一行 12px `--text-3` 提示 `↔ 共 N 列，可左右滑动查看`（仅 JS 生成宽表时出现）。
- 响应式生命周期：`matchMedia('(max-width:720px)')` 的 `change` 回调 `onNarrowChange` 同时 `syncPlaceholder()` 与 `syncWideTables()`；跨 720 断点来回缩放会正确拆/装滚动壳，不留下空 wrapper、重复 table、残留 tabindex 或重复监听。DOM 语义 `<table>` 不变，`flushTable` 的 `data-col` / `data-role` 不受影响。

### 6. 设置与 Mock 诚实

- 地区选择放在设置里，原生 `<select id="selRegion">` 外观：高 46px、圆角 14px、1.5px 边框、纸面底，右侧 `selectWrap` 自绘 16px chevron（`pointer-events:none`），原生箭头隐藏；五种地区值 `cn/jp/intl/usa/all` 与键名不变。设置面板手机底部抽屉/桌面侧浮层结构、不透明纸面底、焦点环与 Esc 关闭行为不变。
- 未选中 Mock 开关：轨道仍 `--paper-2`、边线 `1.5px solid var(--text-3)`、白钮加 1px 描环，保持 44×26 与 `aria-checked` 语义；亮/暗边界均≥3:1。
- **Mock 诚实标识移到输入坞脚注**：状态卡删掉后，启用 Mock（本地开关或 `/health` 返回 `mock:true`）时，`#sessionHint` 显示「Mock 离线演示 · 回答为固定文案，不调用模型」；普通模式显示原句「数字由本地程序算 · 不靠模型记」。`syncMockNotice()` 在初始化、`/health` 同步后、用户切换 `#mockToggle` 时调用；服务器声明 `mock:true` 时同时把 `state.mock` 设为 true 并勾选开关，避免 UI 开关与请求行为脱节。页头不恢复「Mock 演示」徽标，也不新增状态条；演示警示一直在输入框下方的正常视野内。

### 7. 终版不变量与实测

- 不改：回滚后的主标题「查定数、算 Rating、找练习曲、看情报。」、副句「把曲名、定数或现在的 Rating 告诉我。」、Milk-only、五条可编辑示例、字体三栈（衬线仅 Milk/回答/曲名；正文 sans；数字 Bahnschrift/DIN）、纸本靛蓝与奶油 token、真实难度/评级阈值、工具行为与 SSE 协议、数据/API/模型/数据库、设置与口令语义；不 commit/push。
- 当前实测（日志在 `reports/redesign-20261229/evidence/`，完整说明见 [QA.md](reports/redesign-20261229/QA.md) §13）：`pytest` **697 passed**（含本任务新增 10 条静态契约）；ruff All checks passed；内联 JS 语法 OK；旧交互 **21/21**；对话回归 **59/59**；视觉/可访问性 **132/132**；真实本地服务 **15/15**。最终 `design-visual-report.json` 与 `qa-report.json` 的 `targetHashBefore/After` 均为 `ee1f7789…15f104`，与磁盘一致。真实服务 <http://127.0.0.1:8000> 返回 `no-store, max-age=0`，响应字节 172,991 与磁盘一致。
- 对比板与截图：`reports/redesign-20261229/after-qa/`（最终截图）、`qa-parts/compare-index.html`（8 组改前/后）、`mock-proof/ui-home.png`（真实 Mock 模式脚注）。浏览器验证限于 Edge 无头 1440×900、1280×800、1024×768、820×844、390×844、320×844 与 reduced-motion，不等同于全部真机浏览器。

## v1.3 增补：去装饰、留事实（2026-12-29 10:10 · 现行终稿）

> 用户纠偏：「我让你删除红色区域的多余装饰，没让你完全删除该区域的全部关键信息，立刻修正该问题」。v1.2 把状态卡连同事实一起删掉是过度删除；v1.3 的现行口径是**只去装饰，五项关键事实全部保留且可见**。以下覆盖正文、v1.1 与 v1.2 中与此冲突的条目（尤其是 v1.2「左侧只留品牌与底部操作」）。

### 1. 左侧信息架构

- 顶部唯一品牌仍是 `<div class="brand"><h1>Milk</h1></div>`；不新增眉题、副标题、图标、徽章或第二个标题。
- `Milk` 下方恢复五行纯信息 `<dl class="statusFacts" id="statusFacts" aria-label="服务信息">`，五行是 `<div class="fact"><dt>标签</dt><dd>值</dd></div>`：服务↔`#factService`、模型↔`#factModel`、数据↔`#factData`、版本↔`#factVer`、地区↔`#factRegion`。`dd` 初始为 `…`，由 `/health` 与地区设置的运行时同步填入；没有它就不是完整版本。
- 桌面（>1200）：`.statusFacts{margin:34px 4px 0;display:grid;gap:12px}`；`.fact{display:grid;grid-template-columns:auto minmax(0,1fr);gap:14px;align-items:baseline}`；`dt` 为 12px/500 `--rail-muted`（字距 .04em、不换行），`dd` 为 13px/600 `--rail-text` 右对齐、等宽数字、可断行。**无卡片背景（透明）、无边框（0px）、无阴影、无圆点、无分隔线、无「系统状态」标题、无装饰图标、无「Mock 演示」徽标。** 只有服务在线用 `--rail-ok`、模型异常才用 `--rail-warn/--rail-bad` 语义色。
- 平板（≤1200）：同一组事实在 `header.topbar` 的 `facts` 行内用 flex 单行展示，轻量 `gap:3px 18px`，不退回卡片。
- 手机（≤720）：`.statusFacts` 为三列网格，区域 `svc model ver` / `data data region`，`gap:4px 14px`；`dt` 11.5px、`dd` 12.5px，模型名仅在不够时 `text-overflow:ellipsis` 防溢出，正常 `deepseek-flash` 完整显示。它位于品牌按钮行下方、纸页上方，不占用消息滚动区。手机 390 实测顶栏整体高 111.625px，纸页从 y=120 开始，核心消息视口仍足够；不再宣称顶栏 64px 或 98px。
- 地区在左栏仍是**只读文本** `#factRegion`，带 `title="推荐地区，可在设置中修改"`；它不再是按钮/菜单，无下拉箭头、无 44px 伪热区。唯一编辑入口是设置浮层里的原生 `<select id="selRegion">`。选中保存后立即调用同一 `refreshRegionLabel()` 更新 `#factRegion`；左栏只读事实与设置持久化一致。
- 旧 `statusDock` / `statusToggle` / `chip*` 等节点和事件绑定必须为 0；遗留 CSS 选择器仅属历史层，不生成 DOM 不算可见 UI。`tests/unit/test_index_static.py` 以正反测试锁定：五事实存在、非空占位、无旧卡片节点、无 `factRegion` button/select、设置仍是唯一 select、无新增暗示性装饰文字。

### 2. 推荐区小字已删

- 欢迎区只保留主标题、副句、分隔发丝线、目录纸卡；**不显示**「可以这样问」「点一下，填入输入框再改」「五条例句 · 可编辑后发送」「从这些开始」及任何同义教学小字/眉题/编号/箭头。
- `.suggestions` 仍是一张可点的目录纸卡；每行是完整真实问题入口，桌面右侧 `::after`「填入」是操作 affordance，不是额外小字；手机隐藏「填入」，点按整行即填入输入框。五条 `data-q` 与填入、可编辑、再发送行为不变。
- `.welcomeIntro` 下边发丝线与 `.suggestions` 发丝线保持原节奏；删掉头部小字后，纸卡直接接在分隔线下方，桌面 `margin-top:16px`、手机 `14px`，不留空洞。

### 3. 左栏操作与输入坞对齐

- 桌面 `.actions{display:grid;grid-template-columns:1fr 1fr;gap:5px 8px;margin-top:auto;padding-top:22px;border-top:0}`：上内边距负责与输入坞上沿留白，不是残留分隔线。
- 1440×900 实测：`#btnNew` 可视 `top=753 / bottom=801`、`#btnTheme` 可视 `top=806 / bottom=850`（`#btnSettings` 同）；`#inputWrap` `top=753 / bottom=850`。即「新对话」上沿=输入坞上沿 753；底部两个按钮下沿=输入坞下沿 850；左列仍贴合 22px rail 安全边距。按钮尺寸与 ≥44px 热区不变，仅对齐；不允许以 margin hack 破坏输入坞内边距/滚动安全区。
- 不改纸页/输入坞主色、圆角、焦点环、五条示例交互、成绩表、图表宽表横滑、对话脚手架与设置面板功能。

### 4. 同时保留的精修成果（不得被本次回退）

- 手机成绩账行：按真实 `td.diff-*` 整圈低饱和难度微染边框，无左缘色条；首行曲名 hero、右侧 Rating 大数字，达成率/评级章、难度签/定数两列排列；徽标实底与描边规则不变。
- 工具脚注：受控内联 SVG 状态图标 + 文字；失败原因块浅红底/圆角/圆点/全边；手机部分完成时动作组右对齐同行；代码卡深蓝扁平条。
- 未知普通宽表：仅桌面非成绩 ≥6 列进入横滑壳，首列粘滞，原子列不折行，`↔` 提示；手机仍竖排字段卡，识别出的成绩表永不走此分支。
- 设置：地区/访问口令/Mock 开关；未选开关边界 ≥3:1；亮暗面板不透明。Mock 开启时输入坞脚注显示「Mock 离线演示 · 回答为固定文案，不调用模型」，普通模式「数字由本地程序算 · 不靠模型记」；左栏 Model 在 Mock 下只是模型名，不再有额外 Mock 徽标。
- 手机日志 `.can-jump` 下缘 22px 渐隐，`回到底部` 按钮与输入坞动作不遮数值；滚动/跳转行为不变。
- 全页无外部字体/图片/脚本；字体栈、纸本靛蓝 token、14 档评级阈值、难度色与真实数据派生逻辑不变。

### 5. v1.3 验收（2026-12-29 10:10，全部实测）

- 产品单文件 [index.html](miruku/api/static/index.html)：177,429 bytes，SHA-256 `4ee69252ff5498467c2ecb1354717ec8c1b5cfbebaeedcf5951694e2eebff547`；构建前后 QA 记录的 `targetHashBefore/After` 相同。
- `pytest -o addopts="" -q`：**698 passed**（687 基线 + 11 条静态契约；`tests/unit/test_index_static.py` 23 passed），0 failed / 0 skipped；ruff All checks passed；`check_test_baseline.py` PASS（文档 698 与实测一致）；内联 JS syntax OK。
- `webui_check.cjs` 21/21；`webui_conversation_check.cjs` **59/59**；`design_visual_check.cjs` **132/132**（22 张截图 + 宽表右端扩展图）；`design_compare_shots.cjs` 8 组对比 + 19 张扩展图；`live_8000_check.cjs` **15/15**，真实 HTTP 200、`Cache-Control: no-store, max-age=0`，响应字节 177,429 与磁盘哈希一致。
- 事实几何：桌面五项全部 `bg=rgba(0,0,0,0), border=0px, shadow=none, decoration=0, clipped=false`；手机五项全部在 header 内、无装饰、无裁切、总计不横向溢出。亮/暗主题、1440×900 / 1024×900 / 820×1000 / 390×844 视口、1280×800 对话回归及 reduced-motion 均通过。
- 当前主口径报告：[REPORT.md](reports/redesign-20261229/REPORT.md) v1.3；原始实测 [QA.md](reports/redesign-20261229/QA.md) §14；最终截图 `reports/redesign-20261229/after-qa/`（含 `live-8000-home-light.png` / `live-8000-home-dark.png`）与对比板 `qa-parts/compare-index.html`。
