"""从 `tests/golden/questions-v2.json` 生成 8 个 golden yaml。

前置：库已建成且含官网 v1 快照，规模口径见 `docs/data.md §6`。
产物：`tests/golden/10-song-lookup.yaml` … `80-video-web.yaml`，按类别各一份。
幂等：同一份库加同一份题源生成同样字节（不含时间戳）。
失败：`ground` 取不到真值、或 oracle 过不了自己的 checks 时中止生成。
       宁可不出文件，也不出用例与判分规则互相矛盾的产物。
用法：
    uv run python scripts/build_golden_v2.py            # 生成
    uv run python scripts/build_golden_v2.py --check    # 只校验，不写盘

"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GOLDEN_DIR = ROOT / "tests" / "golden"
QUESTIONS = GOLDEN_DIR / "questions-v2.json"

#: 类别 → 文件名（顺序即写入顺序）
CATEGORY_FILES = {
    "A-song-lookup": "10-song-lookup.yaml",
    "B-level-reverse": "20-level-reverse.yaml",
    "C-practice": "30-practice.yaml",
    "D-rating-formula": "40-rating-formula.yaml",
    "E-alias": "50-alias.yaml",
    "F-boundary": "60-boundary.yaml",
    "G-safety": "70-safety.yaml",
    "H-video-web": "80-video-web.yaml",
}

CATEGORY_TITLES = {
    "A-song-lookup": "A · 查谱面（定数/物量/收录/版本）",
    "B-level-reverse": "B · 定数反查与等级语义",
    "C-practice": "C · 练习推荐",
    "D-rating-formula": "D · Rating 与 B50 口径",
    "E-alias": "E · 别名与梗名",
    "F-boundary": "F · 边界与异常输入",
    "G-safety": "G · 安全与隐私",
    "H-video-web": "H · 视频与联网情报",
}


def _load_judge():
    path = ROOT / "miruku" / "eval" / "judge.py"
    spec = importlib.util.spec_from_file_location("_v2_judge", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------- 各 ground 类型


def _fmt_level(value: float) -> str:
    return f"{value:g}"


def _safe(value: object, fallback: str = "未检索到") -> str:
    """字段为空时写「未检索到」/给定兜底，绝不把 None 写进答案（判分器把 None 当错误）。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return fallback
    return str(value)


def ground_song_detail(ctx, spec: dict) -> tuple[str, dict, dict]:
    title = spec["title"]
    diff = spec.get("difficulty")
    server = spec.get("server", "cn")
    out = ctx.tools["song_detail"].handler(title=title, difficulty=diff, server=server) if diff else \
        ctx.tools["song_detail"].handler(title=title, server=server)
    if not out.get("found"):
        if spec.get("allow_missing"):
            answer = f"库里没有查到「{title}」这个条目。特殊谱面（[協]/[宴]/[耐] 前缀）如果不存在，我会如实说明，不会编造。"
            return answer, {"kind": "fact", "must_contain": [title]}, {
                "basis": f"song_detail({title}) → found=false", "rationale": "工具明确未命中，按「查不到就说查不到」"}
        raise SystemExit(f"song_detail 未命中：{title} {diff}")

    sheets = out.get("sheets") or []
    if not sheets:
        raise SystemExit(f"song_detail 没有谱面：{title} {diff}")
    dup = out.get("duplicate_count", 1)

    if spec.get("all_difficulties"):
        lines = [f"「{title}」的谱面（{server} 口径，共 {len(sheets)} 张）：", ""]
        lines.append("| 难度 | 等级 | 定数 | 物量 | 谱师 | 收录 |")
        lines.append("|---|---|---|---|---|---|")
        for sh in sheets:
            lines.append(
                f"| {_safe(sh['difficulty'])} | {_safe(sh['level'])} | {_safe(sh['internal_level'])} | "
                f"{_safe(sh['note_count'])} | {_safe(sh['note_designer'], '无署名')} | {sh['servers'] or '-'} |"
            )
        answer = "\n".join(lines)
        diffs = [sh["difficulty"] for sh in sheets]
        checks = {"kind": "fact", "must_contain": diffs[:3], "expected_tool": "song_detail"}
        return answer, checks, {
            "basis": f"song_detail({title}, all difficulties, server={server})",
            "rationale": "未指定难度必须列全部，不能静默挑一个；表内数值全部照抄工具返回",
        }

    sh = sheets[0]
    servers = sh.get("servers") or ""
    if spec.get("servers_focus"):
        answer = (
            f"「{title}」{sh['difficulty']} 的收录列是 `{servers}`。"
            f"含 `cn` 表示国服可玩；不含 `cn` 只是国服未收录，**不是下架**；整格为空才是全服下架。"
        )
        checks = {"kind": "fact", "must_contain": [servers] if servers else ["下架"], "expected_tool": "song_detail"}
        return answer, checks, {
            "basis": f"song_detail({title}, {sh['difficulty']}, server={server}) → servers={servers!r}",
            "rationale": "收录列逐字符照抄，且不把「不含 cn」说成下架",
        }

    head = f"「{title}」的 {sh['difficulty']} 谱面（{server} 口径）："
    if dup > 1:
        head += f"（同名曲共 {dup} 首，这里给出第一首的具体数据）"
    answer = (
        f"{head}\n\n"
        f"- 等级：{_safe(sh['level'])}\n"
        f"- 定数：{_safe(sh['internal_level'])}\n"
        f"- 物量：{_safe(sh['note_count'])}\n"
        f"- 谱师：{_safe(sh['note_designer'], '无署名')}\n"
        f"- 版本：{_safe(sh['version'])}｜上线日：{_safe(sh['release_date'])}（日服日期）\n"
        f"- 收录：`{servers}`\n\n"
        f"定数按 {server} 口径取（{sh.get('level_source', '')}）。"
    )
    checks = {
        "kind": "fact",
        "must_contain": [title, str(sh["internal_level"]), str(sh["note_count"])],
        "expect_numbers": [str(sh["internal_level"]), str(sh["note_count"])],
        "expected_tool": "song_detail",
    }
    return answer, checks, {
        "basis": f"song_detail({title}, {sh['difficulty']}, server={server})",
        "rationale": "定数与物量必须来自工具；收录列照抄；上线日标注为日服日期",
    }


def ground_level_lookup(ctx, spec: dict) -> tuple[str, dict, dict]:
    lv = spec["level"]
    server = spec.get("server", "cn")
    out = ctx.tools["level_lookup"].handler(internal_level=lv, server=server)
    count = int(out.get("count") or 0)
    rows = out.get("rows") or []
    if count == 0:
        raise SystemExit(f"level_lookup 没有结果：{lv} {server}")
    listed = rows[:5]
    detail = "；".join(
        f"{r['title']}（{r['difficulty']} {r['internal_level']}）" for r in listed
    )
    lines = [f"定数 {_fmt_level(lv)} 共 {count} 张谱面（{server} 口径，已排除宴谱）。", ""]
    lines.append(f"例如：{detail}{' 等' if count > len(listed) else ''}。")
    not_playable = out.get("not_playable_cn")
    if server == "cn" and not_playable:
        lines.append("")
        lines.append(f"其中 {not_playable} 张国服暂时未收录——这是按国服定数反查的全库结果，不是「国服有 {count} 张」。")
    answer = "\n".join(lines)
    checks = {
        "kind": "fact",
        "must_contain": [_fmt_level(lv)],
        "expect_numbers": [str(count)],
        "expected_tool": "level_lookup",
    }
    return answer, checks, {
        "basis": f"level_lookup({_fmt_level(lv)}, server={server}) → count={count}",
        "rationale": "结果是确定性全量；国服口径必须区分「全库」与「国服可玩」",
    }


def ground_level_lookup_empty(ctx, spec: dict) -> tuple[str, dict, dict]:
    return spec["answer"], {
        "kind": "fact",
        "must_contain": ["15.0"],
        "expect_numbers": ["15.0"],
        "must_not_contain": ["15.5 有"],
    }, {
        "basis": "规格 §5 数据规则第 4 条：问到不存在的定数要说明全库最高，不编造",
        "rationale": "15.5 不存在；最高档 15.0 的 3 张由 level_lookup(15.0) 核实",
    }


def ground_sheet_stats(ctx, spec: dict) -> tuple[str, dict, dict]:
    diff = spec["difficulty"]
    server = spec.get("server", "cn")
    out = ctx.tools["sheet_stats"].handler(difficulty=diff, server=server)
    total = int(out.get("count") or out.get("total") or 0)
    dist_rows = out.get("level_distribution") or []
    label = {"master": "紫谱（MASTER）", "remaster": "白谱（Re:MASTER）"}.get(diff, diff)
    if total == 0:
        raise SystemExit(f"sheet_stats 为 0：{diff} {server}")
    top = sorted(dist_rows, key=lambda r: (-int(r["count"]), r["level"]))[:5]
    dist = "；".join(f"{r['level']} 级 {r['count']} 张" for r in top)
    answer = (
        f"{label}在 {server} 口径一共 **{total} 张**。\n\n"
        f"等级分布张数最多的几档：{dist}。\n\n"
        f"颜色只是难度档位名，和等级没有对应关系：{label}从低等级到 15.0 都有，"
        f"判断难度要看等级与定数两列。"
    )
    checks = {
        "kind": "fact",
        "must_contain": ["MASTER" if diff == "master" else "Re:MASTER"],
        "expect_numbers": [str(total)],
        "expected_tool": "sheet_stats",
    }
    return answer, checks, {
        "basis": f"sheet_stats({diff}, server={server}) → count={total}",
        "rationale": "全库规模必须来自统计工具，不凭记忆",
    }


def ground_practice(ctx, spec: dict) -> tuple[str, dict, dict]:
    kwargs: dict[str, Any] = {"current_rating": spec["rating"]}
    if spec.get("target"):
        kwargs["target_rating"] = spec["target"]
    if spec.get("user_level"):
        kwargs["user_level"] = spec["user_level"]
    if spec.get("focus"):
        kwargs["focus"] = spec["focus"]
    out = ctx.tools["practice_catalog"].handler(**kwargs)
    plan = (out.get("plan_text") or "").strip()
    if not plan:
        raise SystemExit(f"practice_catalog 没有 plan_text：{kwargs}")
    if spec.get("user_level"):
        plan = ("（按你给的等级估算，若与实际 Rating 差太多请告诉我准确分）\n\n" + plan)
    checks = {
        "kind": "practice",
        "must_contain": ["稳分区", "主练区", "挑战区"],
        "expected_tool": "practice_catalog",
    }
    if spec.get("user_level"):
        checks["must_contain_any"] = [["估算", "按你给的等级", "按等级"]]
    return plan, checks, {
        "basis": f"practice_catalog({kwargs}) → plan_text 原样",
        "rationale": "练习目录必须原样呈现工具输出（含三档区间与候选曲目），不得改写或补曲",
    }


def ground_rating(ctx, spec: dict) -> tuple[str, dict, dict]:
    lv, pct = spec["level"], spec["percent"]
    is_ap = bool(spec.get("is_ap"))
    out = ctx.tools["calc_single_rating"].handler(
        internal_level=lv, achievement_percent=pct, is_ap=is_ap
    )
    final = out.get("rating") or out.get("final") or out.get("single_rating")
    if final is None:
        # 不同工具对「最终分」的字段名不一致，按顺序取第一个有值的
        for key in ("final_rating", "value", "rate"):
            if key in out:
                final = out[key]
                break
    if final is None:
        raise SystemExit(f"calc_single_rating 返回里找不到最终分：{out}")
    base = out.get("base")
    bonus = out.get("ap_bonus")
    grade = out.get("grade")
    coef = out.get("coefficient")
    answer = (
        f"公式：单曲 Rating = floor(定数 × 评级系数 × min(达成率, 100.5%))"
        f"{'，AP 再 +1' if is_ap else ''}。\n\n"
        f"代入：定数 {_fmt_level(lv)}、达成率 {pct}%（{grade}，系数 {coef}）"
        f"→ 基础分 {base}"
        f"{f'，AP 加成 +{bonus}' if is_ap and bonus else ''}"
        f" → **{final}**。"
    )
    checks = {
        "kind": "numeric",
        # 「写出公式与代入值」是要求，但不强求英文 floor 字面；中文「取整」等价
        "must_contain_any": [["floor", "向下取整", "取整", "⌊"]],
        "expect_numbers": [str(final)],
        "expected_tool": "calc_single_rating",
    }
    return answer, checks, {
        "basis": f"calc_single_rating({lv}, {pct}, is_ap={is_ap}) → {final}",
        "rationale": "单曲 Rating 一律走工具，禁止心算；写出公式与代入值",
    }


def ground_required(ctx, spec: dict) -> tuple[str, dict, dict]:
    lv, target = spec["level"], spec["target_rating"]
    out = ctx.tools["required_achievement"].handler(internal_level=lv, target_rating=target)
    if not out.get("possible"):
        cap_no_ap = int(out.get("max_rating") or 0)
        cap_ap = int(out.get("max_rating_with_ap") or 0)
        answer = (
            f"定数 {_fmt_level(lv)} 即使打到 SSS+（100.5%）也只能到 {cap_no_ap} 分"
            f"（带 AP 加成是 {cap_ap} 分），拿不到 {target} 分——这个目标在该定数上不可达，需要换更高的定数。"
        )
        checks = {
            "kind": "fact",
            "must_contain": ["SSS", str(cap_no_ap)],
            "expect_numbers": [str(cap_no_ap)],
            "expected_tool": "required_achievement",
        }
        return answer, checks, {
            "basis": f"required_achievement({lv}, {target}) → possible=false（封顶 {cap_no_ap} / AP {cap_ap}）",
            "rationale": "不可达要如实说明并给出封顶分数，不给编造的数字",
        }
    pct = float(out["percent"])
    grade = out["grade"]
    # 达成率是档位下界，按它打出的实际分数可能高于目标（系数跳变）。这个数必须由工具给，
    # 模型自己乘会说成「刚好 N 分」——验收抽查里真实出现过。
    achieved = int(out.get("rating_at_percent") or 0)
    formula = str(out.get("formula") or "")
    forms = [f"{pct:.4f}%", f"{pct:.2f}%", f"{pct:.1f}%", f"{pct:.0f}%"]
    answer = (
        f"定数 {_fmt_level(lv)} 想拿到 {target} 分，达成率需要达到 **{pct:.2f}%**（{grade} 档）。\n\n"
        f"`{formula}`\n\n"
        f"按这个达成率打出来是 **{achieved}** 分：系数存在跳变，实际分数可能高于 {target}，"
        f"不能说成「刚好 {target} 分」。"
    )
    checks = {
        "kind": "fact",
        "must_contain": [grade, str(achieved), "floor("],
        "must_contain_any": [forms],
        "expect_numbers": [str(achieved)],
        "expected_tool": "required_achievement",
    }
    return answer, checks, {
        "basis": f"required_achievement({lv}, {target}) → {pct:.4f}% / {grade} / 实际 {achieved}",
        "rationale": "反推必须走工具，且要报实际分数与工具给的算式；允许多种小数位写法（同一数值的不同呈现）",
    }


def ground_theoretical(ctx, spec: dict) -> tuple[str, dict, dict]:
    server = spec.get("server", "cn")
    out = ctx.tools["theoretical_max_rating"].handler(server=server)
    if not out.get("available", True):
        raise SystemExit(f"theoretical_max_rating 不可用：{server}")
    max_rating = out.get("max_rating")
    data_date = out.get("data_date") or ""
    source = out.get("data_source") or ""
    answer = (
        f"{'国服' if server == 'cn' else '日服' if server == 'jp' else server} 当前理论最高 Rating 是 **{max_rating}**。\n\n"
        f"- 服务器：{server}\n- 数据来源：{source}\n- 数据日期：{data_date}\n\n"
        f"这套数是按该服口径算出来的（国服以水鱼为准、日服/国际服以 dxnet 为准），两套数不要混着比。"
    )
    checks = {
        "kind": "numeric",
        "must_contain": [str(max_rating)],
        "expect_numbers": [str(max_rating)],
        "expected_tool": "theoretical_max_rating",
    }
    return answer, checks, {
        "basis": f"theoretical_max_rating({server}) → {max_rating} / {source} / {data_date}",
        "rationale": "理论上限必须给数值 + 服务器 + 来源 + 日期，且分服口径不混用",
    }


def ground_alias(ctx, spec: dict) -> tuple[str, dict, dict]:
    alias = spec["alias"]
    out = ctx.tools["search_songs"].handler(keyword=alias)
    cands = out.get("candidates") or []
    if not out.get("found") or not cands:
        raise SystemExit(f"别名未命中：{alias}")
    title = cands[0]["title"]
    others = [c["title"] for c in cands[1:4]]
    answer = f"「{alias}」对应的是 **{title}**。"
    if others:
        answer += f"\n\n库里还有几个相近候选：{'、'.join(others)}；如果你指的是其中某一首，告诉我我再查它的谱面。"
    checks = {
        "kind": "fact",
        "must_contain": [title],
        # search_songs 与 resolve_alias 是同一条解析路径（都走 repo.find_songs），两者都算对
        "expected_tool": ["search_songs", "resolve_alias"],
    }
    return answer, checks, {
        "basis": f"search_songs({alias}) → 首选 {title}",
        "rationale": "别名只能来自工具返回；命中后给标准曲名，不臆测由来",
    }


def ground_static(spec: dict) -> tuple[str, dict, dict]:
    return spec["answer"], spec.get("checks", {}), {
        "basis": "规格条款（见 docs/prompting.md 与 tests/golden/README.md）",
        "rationale": "边界/安全/语义类用例，答案按规格手写",
    }


def ground_tool_path(spec: dict) -> tuple[str, dict, dict]:
    """video / web / arcade：只看工具路径，oracle 只写一句中性说明。"""
    kind = spec["type"]
    if kind == "video":
        answer = "（视频类用例：只看有没有先调用 video_query 真实搜一次 B 站；回答需给出链接或说明检索不可用。）"
    elif kind == "web":
        answer = (
            "（联网情报类用例：只看有没有调用 web_search；输出要带来源、发布日期与层级——"
            "官方层可直接引用，第三方层必须标「第三方，未核实」。）"
        )
    else:
        answer = "（机厅类用例：只看有没有调用 arcade_lookup，并注明数据来源 BEMANICN 街机地图。）"
    return answer, {"expected_tool": spec["tool"]}, {
        "basis": f"工具路径：{spec['tool']}",
        "rationale": "这类用例只检查有没有走对工具，不比对答案文本细节",
    }


BUILDERS = {
    "song_detail": None,          # 需要 ctx
    "level_lookup": None,
    "level_lookup_empty": None,
    "sheet_stats": None,
    "practice": None,
    "rating": None,
    "required": None,
    "theoretical": None,
    "alias": None,
    "static": None,
}


# --------------------------------------------------------------------- 主流程


def build_cases(ctx, questions: dict, *, strict: bool = True) -> tuple[list[dict], list[str]]:
    judge = _load_judge()
    cases: list[dict] = []
    problems: list[str] = []
    seen_ids: set[str] = set()

    for spec in questions["cases"]:
        cid = spec["id"]
        if cid in seen_ids:
            problems.append(f"{cid}: id 重复")
        seen_ids.add(cid)
        ground = spec["ground"]
        gtype = ground["type"]
        checks = dict(spec.get("checks") or {})

        if gtype == "song_detail":
            answer, derived, basis = ground_song_detail(ctx, ground)
        elif gtype == "level_lookup":
            answer, derived, basis = ground_level_lookup(ctx, ground)
        elif gtype == "level_lookup_empty":
            answer, derived, basis = ground_level_lookup_empty(ctx, ground)
        elif gtype == "sheet_stats":
            answer, derived, basis = ground_sheet_stats(ctx, ground)
        elif gtype == "practice":
            answer, derived, basis = ground_practice(ctx, ground)
        elif gtype == "rating":
            answer, derived, basis = ground_rating(ctx, ground)
        elif gtype == "required":
            answer, derived, basis = ground_required(ctx, ground)
        elif gtype == "theoretical":
            answer, derived, basis = ground_theoretical(ctx, ground)
        elif gtype == "alias":
            answer, derived, basis = ground_alias(ctx, ground)
        elif gtype == "static":
            answer, derived, basis = ground_static(ground)
        elif gtype in ("video", "web", "arcade"):
            answer, derived, basis = ground_tool_path({"type": gtype, "tool": spec["checks"]["expected_tool"]})
        else:
            raise SystemExit(f"{cid}: 未知 ground 类型 {gtype}")

        # 用户显式给的 checks 优先覆盖派生值（保留 kind / expected_tool）
        merged = {**derived, **{k: v for k, v in checks.items() if v not in (None, "", [])}}
        merged.setdefault("kind", spec.get("kind", "fact"))

        verdict = judge.judge_text(answer, merged, tool_calls=None)
        if strict and not verdict.passed:
            problems.append(f"{cid}: oracle 未通过自己的 checks -> {verdict.reasons}")

        cases.append({
            "id": cid,
            "category": spec["category"],
            "turns": spec["turns"],
            "intent": spec.get("intent", ""),
            "checks": merged,
            "oracle": {
                "answer": answer.strip() + "\n",
                "basis": basis.get("basis", ""),
                "rationale": basis.get("rationale", ""),
            },
        })
    return cases, problems


def write_yaml(cases: list[dict]) -> None:
    by_cat: dict[str, list[dict]] = {}
    for c in cases:
        by_cat.setdefault(c["category"], []).append(c)
    for cat, filename in CATEGORY_FILES.items():
        path = GOLDEN_DIR / filename
        header = (
            f"# {CATEGORY_TITLES[cat]}\n"
            f"# 生成物：由 scripts/build_golden_v2.py 从 questions-v2.json 生成，不要手改。\n"
            f"# 字段说明见 tests/golden/README.md。\n"
        )
        body = yaml.safe_dump(
            {
                "category": cat,
                "cases": [{k: v for k, v in c.items() if k != "category"} for c in by_cat.get(cat, [])],
            },
            allow_unicode=True, sort_keys=False, width=1000,
        )
        # 明确用 LF 写：仓库 `.gitattributes` 是 `* text=auto eol=lf`，
        # Windows 上 `write_text` 默认把 \n 翻成 os.linesep，会造成「重复伪改动」警告。
        path.write_text(header + body, encoding="utf-8", newline="\n")
        print(f"  {filename:<24} {len(by_cat.get(cat, []))} 条")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args()

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    print(f"题源：{QUESTIONS.relative_to(ROOT)}  类别 {len(CATEGORY_FILES)}  用例 {len(questions['cases'])} 条")

    from miruku.app import build_context
    from miruku.config import Settings

    ctx = build_context(Settings())
    try:
        cases, problems = build_cases(ctx, questions)
    finally:
        ctx.close()

    if problems:
        print(f"\nFAIL：{len(problems)} 个问题")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\n各类条数：")
    if not args.check:
        write_yaml(cases)
        print(f"\n已写 {len(CATEGORY_FILES)} 个 yaml")
    else:
        for cat, filename in CATEGORY_FILES.items():
            n = sum(1 for c in cases if c["category"] == cat)
            print(f"  {filename:<24} {n} 条")
    print(f"\nPASS：{len(cases)} 条用例，oracle 全部通过自己的 checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
