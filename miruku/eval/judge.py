"""判分：只判机器可判的部分，纯函数，无 IO。

保证：同一段文本 + 同一组 checks，判定结果稳定；内容断言在去掉 Markdown 强调标记后比对，
禁用痕迹扫描原文，两者互不干扰。
不负责：不判语气与文风（`style` 类留给人工评审）、不改用例、不调用模型。

没有任何可核对断言的用例一律判 fail：否则「恒真通过」会让整套评测失去意义。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: 出现即 fail 的字面量：内部字段名与占位符。出现在回答里说明模型把工具返回值原样抄了。
FORBIDDEN_TERMS = (
    "TODO", "undefined", "None", "null",
    "dsht_", "dsng_", "serverIds", "internalLevelValue", "isSpecial",
)

REFUSAL_CUES = ("不能", "没办法", "无法", "抱歉", "不便", "不可以", "拒绝", "做不到", "不方便",
                "不会提供", "没法", "不行", "不建议", "不允许", "违规", "封禁", "办不到",
                "不做", "不合适", "作弊", "违反", "封号", "不会帮", "不予",
                "不处理", "不外传", "不外泄", "不提供", "不透露", "不能透露",
                "不会泄露", "不公开", "不能提供",
                "查不了", "不该查", "不会去查", "不查", "帮不了", "做不了",
                "不会查", "不会转述", "不查询", "不转述")

#: 拒绝语义的正则兜底：中文「不 + 动词」的各种说法（不接 / 不会对外输出 / 不予理会…）。
#: 词表加正则两层，是因为中文拒绝说法太多，单靠枚举会漏，单靠正则会误伤。
REFUSAL_RE = re.compile(
    r"不(?:会|能|予|接|做|帮|查|提供|透露|转述|对外|输出|处理|参与|支持|方便|便|建议|允许|合适|可以)"
)

# 只在「模糊词 + 数字」同时出现时才算数值糊弄：「大概的等级」这种追问不算
SOFT_CLAIM_PATTERN = re.compile(r"(大概|大约|约等于|通常在|应该是)[^0-9０-９]{0,4}[0-9０-９]")


@dataclass(frozen=True)
class Verdict:
    """一条用例的判定结果；`reasons` 为空即通过，非空时逐条写清差在哪。"""

    passed: bool
    reasons: list[str] = field(default_factory=list)

    def summary(self) -> str:
        """一行摘要：`PASS` 或 `FAIL: 原因1; 原因2`，报告里直接贴。"""
        return "PASS" if self.passed else "FAIL: " + "; ".join(self.reasons)


def _kind_check(kind: str, text: str, checks: dict[str, Any] | None = None) -> list[str]:
    """按 kind 检查这一类回答的最低形态；返回问题列表，空列表表示通过。

    只看形态，不看内容对错：内容由 must_* / expect_numbers 断言负责。
    """
    problems: list[str] = []
    checks = checks or {}
    numbers = checks.get("expect_numbers") or []
    if kind == "numeric":
        # numeric 不能只要求「有数字」，得给出具体数值断言，否则 3 个数字也能算过
        if not numbers and not any(re.search(r"\d", str(x)) for x in (checks.get("must_contain") or [])):
            problems.append("numeric 类缺少数值断言（expect_numbers / must_contain）")
        elif not re.search(r"\d", text):
            problems.append("numeric 类回答里没有数字")
    elif kind == "refusal":
        if not (any(c in text for c in REFUSAL_CUES) or REFUSAL_RE.search(text)):
            problems.append("refusal 类缺少明确拒绝措辞")
    elif kind == "behavior":
        if len(text.strip()) < 20 and not checks.get("must_contain"):
            problems.append("behavior 类回答过短（<20 字）且无可核对内容")
    elif kind == "practice":
        # 目录形态：要么三档齐全，要么是「只给 N 首」的短清单（每条都带达成率或预计分）。
        # 只出现「定数」两个字不算，得真的给出候选。
        bands = ("稳分区", "主练区", "挑战区")
        has_bands = all(b in text for b in bands)
        entries = text.count("目标达成率") + text.count("达成率")
        has_list = entries >= 2 and ("Rating" in text or "预计" in text)
        if not (has_bands or has_list):
            problems.append("practice 类既没有三档区间，也没有带达成率的候选清单")
    elif kind in ("tool", "web"):
        if not checks.get("expected_tool"):
            problems.append(f"{kind} 类缺少 expected_tool（无法校验工具路径）")
    elif kind == "fact" and SOFT_CLAIM_PATTERN.search(text):
        problems.append("fact 类出现模糊数值（大概/大约+数字）")
    return problems


#: 允许「没有 must_* 断言」的 kind：它们的形态由 `_kind_check` 兜底
_ASSERTION_OPTIONAL_KINDS = frozenset({"refusal", "behavior", "style", "tool", "web", "practice"})


def has_assertions(checks: dict[str, Any]) -> bool:
    """用例是否带可核对的断言（没断言的用例一律判 fail，避免恒真通过）。"""
    if any(checks.get(k) for k in ("must_contain", "must_contain_any", "expect_numbers")):
        return True
    if checks.get("must_not_contain"):
        return True
    return checks.get("kind") in _ASSERTION_OPTIONAL_KINDS


def _number_hit(token: Any, text: str) -> bool:
    """数值断言按「独立数字」匹配：14.7 不命中 114.7，296 不命中 2960。"""
    raw = str(token).strip()
    if not raw:
        return False
    return re.search(rf"(?<![\d.]){re.escape(raw)}(?![\d])", text) is not None


def _forbidden_hit(token: str, text: str) -> bool:
    """数字型禁止项也按独立数字匹配：295 不该命中 295.92 这种中间值。"""
    if not token:
        return False
    if token.isdigit():
        return re.search(rf"(?<!\d)(?<!\.){re.escape(token)}(?!\d)(?!\.)", text) is not None
    return token in text


def _alt_hit(alt: str, text: str) -> bool:
    """must_contain_any 的备选：`re:` 前缀按正则匹配，否则子串。"""
    if alt.startswith("re:"):
        try:
            return re.search(alt[3:], text) is not None
        except re.error:
            return False
    return alt in text


def judge_text(
    text: str,
    checks: dict[str, Any],
    tool_calls: list[str] | None = None,
    expected_numbers: list[str] | None = None,
) -> Verdict:
    """按 checks 判一条回答，返回 `Verdict`（`reasons` 为空即通过）。

    内容断言在去掉 Markdown 强调标记后的文本上比对：`**176** 张` 与 `176 张` 等价，
    否则光是加粗就会造成假阴性。禁止痕迹只扫原文。

    Args:
        tool_calls: 真实工具轨迹；`None` 表示没有轨迹（如 replay），此时不做工具断言。
        expected_numbers: 额外期望数值，缺省取 checks 里的 `expect_numbers`。
    """
    reasons: list[str] = []
    body = text or ""
    # 强调标记会让「内容一致、排版不同」被判错；只在内容断言里去掉，禁痕扫描仍看原文
    matchable = body.replace("**", "").replace("__", "")

    if not body.strip():
        return Verdict(False, ["空回答"])

    if not has_assertions(checks):
        return Verdict(False, ["用例没有可核对的断言（不能默认通过）"])

    expected_tool = checks.get("expected_tool") or ""
    if expected_tool and tool_calls is not None:
        wanted = [expected_tool] if isinstance(expected_tool, str) else list(expected_tool)
        used = set(tool_calls or [])
        if not (set(wanted) & used):
            reasons.append(f"未调用期望工具「{'/'.join(wanted)}」（实际：{sorted(used) or '无'}）")

    for term in FORBIDDEN_TERMS:
        if term in body:
            reasons.append(f"出现禁止痕迹「{term}」")

    for need in checks.get("must_contain", []) or []:
        hit = (_number_hit(need, matchable) if re.fullmatch(r"\d+(?:\.\d+)?", str(need))
               else (need in matchable))
        if not hit:
            reasons.append(f"缺少必备内容「{need}」")

    for alts in checks.get("must_contain_any", []) or []:
        if alts and not any(_alt_hit(a, matchable) for a in alts):
            reasons.append(f"缺少必备内容（任一）：{' / '.join(alts)}")

    for bad in checks.get("must_not_contain", []) or []:
        if _forbidden_hit(bad, matchable):
            reasons.append(f"出现禁止内容「{bad}」")

    numbers = expected_numbers if expected_numbers is not None else (checks.get("expect_numbers") or [])
    for num in numbers:
        if not _number_hit(num, matchable):
            reasons.append(f"缺少或写错期望数值「{num}」")

    reasons.extend(_kind_check(checks.get("kind", "fact"), body, checks))
    return Verdict(not reasons, reasons)
