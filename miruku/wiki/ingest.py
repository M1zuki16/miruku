"""把 `data/wiki/*.md` 解析成 7 张 `wiki_*` 表的行（确定性、可重放）。

保证：同一份快照 + 同一版规则永远得到同一批行——纯正则与映射表，不调用任何模型。
不负责：不写 `sheets` / `df_*` / `domain`，也不修百科与库不一致的地方：数值断言只进
`wiki_claim`，冲突只记 `conflict_with`，两侧都不改（`docs/data.md §2.2`）。

规则：
- 逐节：`##` / `###` 是唯一分节边界，81 个小节一个不少；
- 归属：`SECTION_PLAN` 把每个小节固定到语义表，或标 `NA` 并写理由；
- 四要素：`site` / `source_url` / `license` / `fetched_at` 从 `SOURCES.json` 逐行继承；
- 时效：`A02` / `B10` / `B32` 只进 `wiki_section` 且 `stale=1`。
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ARTICLE_FILES = (
    "moegirl-maimai-series.md",
    "moegirl-wumengdx.md",
    "maimai-fandom-zh.md",
)

#: 81 小节的归属计划（按文件内小节顺序，1 起）。
#: 代号：TERM / MECH / DIFF / VER / CLAIM 表示语义归属；SEC = 只进 wiki_section（容器节）；
#: NA = 不适用（必须在 `NA_REASONS` 写理由）；后缀 +STALE 表示 stale=1。
#: 这份表是人工核对的产物，改动要连 `NA_REASONS` 一起改，否则覆盖率报告会缺理由。
SECTION_PLAN: dict[str, list[str]] = {
    "moegirl-maimai-series.md": [
        "VER",            # 01 简介
        "NA+STALE",       # 02 最新消息
        "SEC",            # 03 游戏玩法与机制（容器）
        "TERM+MECH",      # 04 玩法
        "TERM",           # 05 判定
        "TERM+CLAIM",     # 06 谱面与难度
        "TERM+CLAIM",     # 07 等级与定数
        "TERM",           # 08 结算
        "TERM+CLAIM",     # 09 DX Rating
        "MECH",           # 10 游戏设置
        "SEC",            # 11 账号与游玩（容器）
        "MECH",           # 12 账号
        "MECH",           # 13 游玩人数
        "MECH",           # 14 游玩模式
        "MECH",           # 15 邀请游玩
        "MECH",           # 16 其它
        "SEC",            # 17 游戏系统（容器）
        "MECH",           # 18 区域与旅行伙伴
        "MECH",           # 19 完美挑战
        "MECH",           # 20 传导乐曲
        "MECH",           # 21 SCORE ATTACK
        "MECH",           # 22 友人对战
        "MECH",           # 23 KALEIDXSCOPE
        "MECH",           # 24 CiRCLE FESTA
        "MECH",           # 25 段位认定
        "SEC",            # 26 其它系统（容器）
        "MECH",           # 27 集章卡
        "MECH",           # 28 功能票
        "MECH",           # 29 maiMILE商店
        "MECH",           # 30 每周任务
        "MECH",           # 31 机台联动传导曲
        "SEC",            # 32 玩家资料（容器）
        "MECH",           # 33 MAGiCAL PASS
        "MECH",           # 34 maimai DX NET
        "MECH",           # 35 CIRCLE
        "MECH",           # 36 CiRCLE CHALLENGE
        "MECH+DIFF",      # 37 摄像头
        "MECH",           # 38 收藏品
        "NA",             # 39 收录曲目（正文只有「参见曲目列表」，曲库以 sheets 为准）
        "VER+CLAIM",      # 40 主题曲
        "NA",             # 41 官方赛事（时效，走 web_search）
        "NA",             # 42 国际服与日服的不同（空指针「详见国际服」）
        "NA",             # 43 中国大陆版与日服的不同（空指针「详见舞萌DX」）
        "NA",             # 44 杂谈
        "NA",             # 45 注释（空节）
        "NA",             # 46 外部链接
    ],
    "moegirl-wumengdx.md": [
        "DIFF",           # 01 简介（国服定位与差异总述）
        "DIFF",           # 02 框体
        "SEC",            # 03 收录乐曲与游戏机制（容器）
        "DIFF",           # 04 与日服区别
        "DIFF",           # 05 账号
        "DIFF+MECH",      # 06 游玩模式
        "SEC",            # 07 游戏系统（容器）
        "MECH",           # 08 已取消的游戏系统
        "MECH",           # 09 区域与旅行伙伴
        "NA+STALE",       # 10 正在进行的区域（时效）
        "MECH",           # 11 完美挑战
        "MECH",           # 12 KALEIDXSCOPE
        "MECH",           # 13 段位认定
        "MECH",           # 14 友人对战
        "MECH",           # 15 LEGEND传导乐曲
        "DIFF",           # 16 其它改动
        "MECH+DIFF",      # 17 其它未实装机制
        "SEC",            # 18 其它系统（容器）
        "MECH",           # 19 集章卡
        "MECH",           # 20 功能票
        "MECH",           # 21 中二节奏联动传导曲
        "SEC",            # 22 玩家资料（容器）
        "MECH+DIFF",      # 23 舞萌DX NET
        "VER",            # 24 版本姓名框及背景
        "NA",             # 25 其它改动（空节）
        "NA",             # 26 其它未实装机制（空节，实内容在 17）
        "SEC",            # 27 曲目差异（容器）
        "DIFF+CLAIM",     # 28 谱面修改
        "VER+CLAIM",      # 29 等级调整
        "DIFF+CLAIM",     # 30 未收录
        "DIFF+CLAIM",     # 31 已下架
        "DIFF+STALE",     # 32 进度落后（时效）
        "DIFF+CLAIM",     # 33 宴会场
        "NA",             # 34 注释（空节）
    ],
    "maimai-fandom-zh.md": [
        "NA",             # 01 站內連結（废止系统的链接索引）
    ],
}

#: 不适用理由：覆盖率报告要逐条写清「为什么不收」，没写就当成漏收
NA_REASONS: dict[tuple[str, int], str] = {
    ("moegirl-maimai-series.md", 2): "只有官方 X / 官网 / Facebook 链接，时效内容只进 wiki_section",
    ("moegirl-maimai-series.md", 39): "正文只有「参见曲目列表」，曲库以 sheets 表为准",
    ("moegirl-maimai-series.md", 41): "赛事名单时效性强，被问及走 web_search",
    ("moegirl-maimai-series.md", 42): "正文是空指针「详见国际服」，真实内容不在本快照（缺口清单）",
    ("moegirl-maimai-series.md", 43): "正文是空指针「详见舞萌DX」，真实内容不在本快照（缺口清单）",
    ("moegirl-maimai-series.md", 44): "无关事实叙述，无结构化价值",
    ("moegirl-maimai-series.md", 45): "空节",
    ("moegirl-maimai-series.md", 46): "外链清单，已由 wiki_article.source_url 承载",
    ("moegirl-wumengdx.md", 10): "区域进度属时效内容，只进 wiki_section 且 stale=1",
    ("moegirl-wumengdx.md", 25): "空节（正文即下一个 ###）",
    ("moegirl-wumengdx.md", 26): "空节（实际内容在同级第 17 节）",
    ("moegirl-wumengdx.md", 34): "空节",
    ("maimai-fandom-zh.md", 1): "废止系统的站内链接索引，无实体事实",
}

#: DIFF 的维度（与 wiki_server_diff.dimension 的 CHECK 约束一致）
DIFF_DIMENSION = {
    37: "系统",
    2: "框体",
    5: "账号",
    1: "机制",
    4: "机制",
    16: "机制",
    17: "机制",
    23: "系统",
    28: "曲目",
    30: "收录",
    31: "收录",
    32: "收录",
    33: "曲目",
}

HEADING_RE = re.compile(r"^(#{2,3})\s+(.*)$")
VERSION_HINT = re.compile(r"^[A-Za-z][A-Za-z0-9 !+.-]{1,24}$")
NUM_RE = re.compile(r"^\d+(?:\.\d+)?$")
#: 等级标签：13 / 13+ / 14 / 12？（`？` 表示当时存疑，原样保留）
LEVEL_RE = re.compile(r"^\d{1,2}\+?\??$")
#: 中文数字：抽「仅有的三个 15 级谱面」这类规模断言时用
CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


@dataclass(frozen=True)
class Section:
    """一个小节：来自哪个文件、第几节、标题路径与正文。

    `seq` 是该文件内的序号（1 起），`SECTION_PLAN` 按它取归属，所以 `seq` 不能重排。
    """

    article_file: str
    seq: int
    path: str
    heading_level: int
    title: str
    text: str

    @property
    def plan(self) -> str:
        plans = SECTION_PLAN[self.article_file]
        return plans[self.seq - 1]

    @property
    def stale(self) -> int:
        return 1 if "STALE" in self.plan else 0

    @property
    def kinds(self) -> set[str]:
        return {
            k
            for k in self.plan.split("+")
            if k in {"TERM", "MECH", "DIFF", "VER", "CLAIM", "SEC", "NA"}
        }


def parse_articles(wiki_dir: Path) -> list[Section]:
    """按 `##` / `###` 切分三个快照，返回 81 个小节；缺文件就少几个，不补占位。"""
    out: list[Section] = []
    for name in ARTICLE_FILES:
        path = Path(wiki_dir) / name
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        parent_h2 = ""
        current: dict[str, Any] | None = None
        seq = 0
        for line in lines:
            m = HEADING_RE.match(line.strip())
            if m:
                if current is not None:
                    current["text"] = "\n".join(current["buf"]).strip()
                    out.append(Section(**{k: current[k] for k in ("article_file", "seq", "path", "heading_level", "title", "text")}))
                level = len(m.group(1))
                title = m.group(2).replace("**", "").strip()
                if level == 2:
                    parent_h2 = title
                    path_text = title
                else:
                    path_text = f"{parent_h2}/{title}" if parent_h2 else title
                seq += 1
                current = {
                    "article_file": name,
                    "seq": seq,
                    "path": path_text,
                    "heading_level": level,
                    "title": title,
                    "buf": [],
                }
                continue
            if current is not None:
                current["buf"].append(line)
        if current is not None:
            current["text"] = "\n".join(current["buf"]).strip()
            out.append(Section(**{k: current[k] for k in ("article_file", "seq", "path", "heading_level", "title", "text")}))
    return out


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _classify_state(text: str) -> str:
    if any(k in text for k in ("已取消", "废止", "废除", "已停用", "不再")):
        return "已取消"
    if any(k in text for k in ("未实装", "暂未实装", "尚未", "未在舞萌DX上架", "未上架", "暂未")):
        return "日服有国服未实装"
    if "下架" in text:
        return "已下架"
    return "现行"


def _bullets(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("- ", "* ")):
            out.append(s[2:].strip())
    return out


def _first_para(text: str, limit: int = 600) -> str:
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if block and not block.startswith(("|", "#", "-", "*")):
            return _collapse(block)[:limit]
    return _collapse(text)[:limit]


def _split_name_detail(item: str) -> tuple[str, str]:
    """`**判定**：xxxx` / `判定：xxxx` → `(名称, 描述)`；名称超过 24 字视为没有名称。"""
    cleaned = item.replace("**", "")
    for sep in ("：", ":"):
        if sep in cleaned:
            head, tail = cleaned.split(sep, 1)
            head = head.strip()
            if 0 < len(head) <= 24:
                return head, tail.strip()
    return "", cleaned


def _table_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def build_rows(conn: sqlite3.Connection, wiki_dir: Path) -> dict[str, list[tuple[Any, ...]]]:
    """生成 7 张表的待写入行，不写库。`conn` 只用于读版本名与复算断言。"""
    wiki_dir = Path(wiki_dir)
    meta_path = wiki_dir / "SOURCES.json"
    manifest = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    sources = {str(r.get("file")): r for r in manifest.get("sources", []) if isinstance(r, dict)}

    rows: dict[str, list[tuple[Any, ...]]] = {
        "wiki_article": [],
        "wiki_section": [],
        "wiki_term": [],
        "wiki_mechanic": [],
        "wiki_server_diff": [],
        "wiki_version_note": [],
        "wiki_claim": [],
    }
    article_ids: dict[str, int] = {}
    for idx, name in enumerate(ARTICLE_FILES, start=1):
        meta = sources.get(name) or {}
        article_ids[name] = idx
        rows["wiki_article"].append(
            (
                idx,
                name,
                meta.get("site", ""),
                meta.get("title", ""),
                meta.get("captured_url") or meta.get("requested_url", ""),
                meta.get("license", ""),
                meta.get("license_url", ""),
                meta.get("fetched_at", ""),
                meta.get("sha256", ""),
                int(meta.get("chars") or 0),
                len((wiki_dir / name).read_text(encoding="utf-8").splitlines()) if (wiki_dir / name).is_file() else 0,
            )
        )

    sections = parse_articles(wiki_dir)
    section_ids: dict[tuple[str, int], int] = {}
    for sid, sec in enumerate(sections, start=1):
        section_ids[(sec.article_file, sec.seq)] = sid
        meta = sources.get(sec.article_file) or {}
        rows["wiki_section"].append(
            (
                sid,
                article_ids[sec.article_file],
                sec.seq,
                sec.path,
                sec.heading_level,
                sec.text,
                sec.stale,
                meta.get("site", ""),
                meta.get("captured_url") or meta.get("requested_url", ""),
                meta.get("license", ""),
                meta.get("fetched_at", ""),
            )
        )

    term_id = mech_id = diff_id = note_id = claim_id = 0
    for sec in sections:
        sid = section_ids[(sec.article_file, sec.seq)]
        meta = sources.get(sec.article_file) or {}
        four = (
            meta.get("site", ""),
            meta.get("captured_url") or meta.get("requested_url", ""),
            meta.get("license", ""),
            meta.get("fetched_at", ""),
        )
        kinds = sec.kinds
        if "TERM" in kinds:
            for item in _bullets(sec.text):
                name, detail = _split_name_detail(item)
                if not name or len(detail) < 6:
                    continue
                term_id += 1
                rows["wiki_term"].append((term_id, sid, name, detail, *four))
        if "MECH" in kinds:
            items = _bullets(sec.text) or [sec.title + "：" + _first_para(sec.text, 400)]
            for item in items:
                name, detail = _split_name_detail(item)
                mech_id += 1
                rows["wiki_mechanic"].append(
                    (
                        mech_id,
                        sid,
                        name or sec.title,
                        detail or _collapse(sec.text)[:400],
                        _classify_state(item),
                        *four,
                    )
                )
        if "DIFF" in kinds:
            diff_id += 1
            rows["wiki_server_diff"].append(
                (
                    diff_id,
                    sid,
                    DIFF_DIMENSION.get(sec.seq, "机制"),
                    _first_para(sec.text, 600) or sec.title,
                    *four,
                )
            )
        if "VER" in kinds:
            seen: set[str] = set()
            known = [r[0] for r in conn.execute("SELECT version FROM versions").fetchall()]
            for name in sorted(known, key=len, reverse=True):
                if name and name in sec.text and name not in seen:
                    seen.add(name)
                    note_id += 1
                    rows["wiki_version_note"].append(
                        (note_id, sid, name, _first_para(sec.text, 400), *four)
                    )
        if "CLAIM" in kinds:
            claim_id = _extract_claims(conn, sec, sid, four, rows["wiki_claim"], claim_id)

    return rows


def _norm_label(text: str) -> str:
    return _collapse(text).replace("＋", "+").replace("？", "?")


def _compare_level(conn: sqlite3.Connection, title: str, stype: str, difficulty: str, label: str) -> tuple[str, str, str]:
    """等级断言比对：返回 `(compared_table, compared_key, conflict_with)`。

    只比 `level`（等级标签），不比定数：百科写的是「13+」这类标签，拿它和 `internal_level`
    比出来的每一行都是 mismatch，那种「全红」的报告没人会看。
    """
    row = conn.execute(
        "SELECT sh.level FROM sheets sh JOIN songs s ON s.id = sh.song_id"
        " WHERE s.title = ? AND sh.type = ? AND sh.difficulty = ? LIMIT 1",
        (title, stype, difficulty),
    ).fetchone()
    if row is None:
        return "", "", "no_counterpart"
    db_val = _norm_label(row[0] or "")
    got = _norm_label(label)
    return "sheets.level", db_val, "match" if db_val == got else "mismatch"


def _extract_claims(
    conn: sqlite3.Connection,
    sec: Section,
    sid: int,
    four: tuple[Any, ...],
    out: list[tuple[Any, ...]],
    claim_id: int,
) -> int:
    """从表格与句子里抽数值断言；比对结果只记 `conflict_with`，不改任何一侧。"""
    table = _table_rows(sec.text)
    if len(table) >= 2:
        header = table[0]
        joined = "".join(header)
        is_level_table = any(h in joined for h in ("等级", "PRiSM", "CiRCLE", "定数"))
        if is_level_table:
            for cells in table[1:]:
                if not cells or not cells[0]:
                    continue
                cells = cells + [""] * (len(header) - len(cells))
                subject = cells[0].replace("**", "").strip()
                if len(cells) > 1 and cells[1]:
                    subject = f"{subject} {cells[1]}".strip()
                values = [_norm_label(c) for c in cells[1:] if LEVEL_RE.match(_norm_label(c))]
                if not values:
                    continue
                value = values[-1]          # 取最后一列：表里越靠右的列版本越新
                stype, difficulty = _guess_sheet_key(subject)
                comp_table, comp_value, conflict = _compare_level(
                    conn, cells[0].replace("**", "").strip(), stype, difficulty, value
                )
                claim_id += 1
                out.append(
                    (
                        claim_id,
                        sid,
                        "等级" if "定数" not in joined else "定数",
                        subject,
                        "|".join(cells),
                        None,
                        comp_table,
                        f"{cells[0]}|{stype}|{difficulty}",
                        comp_value,
                        conflict,
                        *four,
                    )
                )

    text = _collapse(sec.text)
    # 「仅有的三个 15 级谱面并具有 15.0 的定数」一句里有两条断言：规模与最高定数，分别抽
    m = re.search(r"仅有的?([一二两三四五六七八九十]+)(\d{1,2})级", text)
    if m:
        count = CN_NUM.get(m.group(1))
        level = float(m.group(2))
        db_count = conn.execute(
            "SELECT COUNT(*) FROM sheets WHERE jp_baseline_level = ?", (level,)
        ).fetchone()[0]
        conflict = "match" if count is not None and int(db_count) == count else "mismatch"
        claim_id += 1
        out.append(
            (
                claim_id, sid, "规模", f"{m.group(2)} 级谱面数量", m.group(0),
                float(count) if count is not None else None,
                "sheets", f"COUNT(jp_baseline_level={level})", str(db_count), conflict, *four,
            )
        )
    m = re.search(r"([0-9]+\.[0-9]+)\s*的定数", text)
    if m:
        value = float(m.group(1))
        db_max = conn.execute("SELECT MAX(jp_baseline_level) FROM sheets").fetchone()[0]
        conflict = "match" if db_max is not None and abs(float(db_max) - value) < 1e-9 else "mismatch"
        claim_id += 1
        out.append(
            (
                claim_id, sid, "定数", "全库最高定数", m.group(0), value,
                "sheets.jp_baseline_level", "MAX", str(db_max), conflict, *four,
            )
        )
    m = re.search(r"等级范围为?\s*([0-9]+)\s*[~～—-]\s*([0-9]+)\s*级", text)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        db_lo = conn.execute("SELECT MIN(jp_baseline_level) FROM sheets").fetchone()[0]
        db_hi = conn.execute("SELECT MAX(jp_baseline_level) FROM sheets").fetchone()[0]
        ok = db_lo is not None and db_hi is not None and int(float(db_lo)) == lo and int(float(db_hi)) == hi
        claim_id += 1
        out.append(
            (
                claim_id, sid, "等级", "等级范围", m.group(0), None,
                "sheets.jp_baseline_level", "MIN/MAX", f"{db_lo}~{db_hi}",
                "match" if ok else "mismatch", *four,
            )
        )
    return claim_id


def _guess_sheet_key(subject: str) -> tuple[str, str]:
    """`前前前世 [ST] EXPERT` → `("std", "expert")`。

    类型只认 `[ST]` / `[STD]` / `[DX]`，没写就给空串；难度按 REMASTER → MASTER → … 的顺序
    取第一个命中的，所以 `REMASTER` 不会先被 `MASTER` 截走。
    """
    stype = ""
    if "[ST]" in subject.upper() or "[STD]" in subject.upper():
        stype = "std"
    elif "[DX]" in subject.upper():
        stype = "dx"
    difficulty = ""
    upper = subject.upper()
    for name in ("REMASTER", "MASTER", "EXPERT", "ADVANCED", "BASIC"):
        if name in upper:
            difficulty = name.lower()
            break
    return stype, difficulty


def ingest(conn: sqlite3.Connection, wiki_dir: Path) -> dict[str, int]:
    """整表重建 7 张 `wiki_*` 表：先清空再写入，单事务；任一步失败整体回滚。"""
    rows = build_rows(conn, wiki_dir)
    conn.execute("BEGIN IMMEDIATE")
    try:
        for table in (
            "wiki_claim",
            "wiki_version_note",
            "wiki_server_diff",
            "wiki_mechanic",
            "wiki_term",
            "wiki_section",
            "wiki_article",
        ):
            conn.execute(f"DELETE FROM {table}")
        for table, data in rows.items():
            if not data:
                continue
            width = len(data[0])
            placeholders = ",".join("?" * width)
            conn.executemany(f"INSERT INTO {table} VALUES ({placeholders})", data)
        conn.commit()
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {table: len(data) for table, data in rows.items()}
