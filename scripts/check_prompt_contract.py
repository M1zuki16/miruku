"""检查 `prompts/10–40` 是否满足 `docs/prompting.md` 的约定。

检查项：四个文件存在且非空、必备章节齐全、不含产品实现细节、不含内部字段名（规则行除外）、
        不含其他产品资产名、`PROMPT_VERSION` 与 `prompts/README.md` 版本表首行一致。
前置与产物：只读，不写盘。
幂等：只读。
失败：有违规退出码 1；`--verbose` 打印逐条。
用法：
    uv run python scripts/check_prompt_contract.py
    uv run python scripts/check_prompt_contract.py --verbose

"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"

#: 运行时加载的四层（顺序即拼装顺序）
LAYERS = ("10-persona.md", "20-tasks.md", "30-tools.md", "40-format.md")

#: 实现细节词：提示词里不许出现
BANNED_WORDS = ("工作流", "插件", "知识库", "片段", "线上")

#: 内部字段名：只在「禁止输出」的规则行里允许出现
INTERNAL_FIELDS = ("dsht_", "dsng_", "serverIds", "internalLevelValue")

#: 其他产品的资产名 / 外部文件名。
#: 冻结导出目录名**拼接构造**：本文件是「禁用清单」而不是它的使用者，
#: 但不能让这个字面量散落在代码里：它只应出现在这份禁用清单里。
_HISTORICAL_EXPORT_DIR = "咪璐库" + "-编译包"
BANNED_ASSETS = (_HISTORICAL_EXPORT_DIR, "03-system-prompt", "1-DXRating知识库",
                 "fuzzy_song_search-code", "rating_practice_catalog-code",
                 "video_query-code", "01-采集表", "02-规格")

#: 判为「禁止性规则行」的标志词（只有这类行可以出现内部字段名）
_PROHIBITION_MARKERS = ("禁止", "不输出", "不要", "不得", "不允许")

#: 每层必备章节（标题文字，出现即算）
REQUIRED_SECTIONS = {
    "10-persona.md": ("安全与隐私", "回复风格"),
    "20-tasks.md": ("数据铁律", "查谱面", "定数反查", "推荐练习", "Rating 计算",
                    "我的成绩", "修改成绩", "视频与联网", "异常与兜底"),
    "30-tools.md": ("硬规则", "意图", "失败处理"),
    "40-format.md": ("谱面表格", "数值", "禁止项"),
}


class Violation:
    def __init__(self, layer: str, line: int, kind: str, detail: str) -> None:
        self.layer, self.line, self.kind, self.detail = layer, line, kind, detail

    def __str__(self) -> str:
        return f"{self.layer}:{self.line} [{self.kind}] {self.detail}"


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _is_prohibition_line(line: str) -> bool:
    return any(m in line for m in _PROHIBITION_MARKERS)


def check_layer(path: Path) -> list[Violation]:
    out: list[Violation] = []
    if not path.is_file():
        return [Violation(path.name, 0, "missing", "文件不存在")]
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        # BOM 会被原样拼进 system prompt 的开头，必须清掉
        out.append(Violation(path.name, 1, "bom", "文件带 UTF-8 BOM（会被注入 system prompt）"))
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        return [Violation(path.name, 0, "empty", "文件为空")]

    for idx, line in enumerate(_lines(path), start=1):
        for w in BANNED_WORDS:
            if w in line:
                out.append(Violation(path.name, idx, "banned-word", f"出现「{w}」：{line.strip()[:80]}"))
        for f in INTERNAL_FIELDS:
            if f in line and not _is_prohibition_line(line):
                out.append(Violation(path.name, idx, "internal-field",
                                     f"出现内部字段名「{f}」且不在禁止性规则行内：{line.strip()[:80]}"))
        for a in BANNED_ASSETS:
            if a in line:
                out.append(Violation(path.name, idx, "external-asset", f"出现外部资产名「{a}」"))

    for section in REQUIRED_SECTIONS.get(path.name, ()):
        if section not in text:
            out.append(Violation(path.name, 0, "missing-section", f"缺少必备章节「{section}」"))
    return out


def check_version(verbose: bool = False) -> list[Violation]:
    """`PROMPT_VERSION` 必须是 semver，且 `prompts/README.md` 的版本表首行要一致。

    版本表**必须有**：以前这里是「README 若列了版本表才比对」，等于没比对 ——
    README 没有表，`docs/prompting.md §6` 承诺的「版本与内容一一对应」就没有执行者。
    """
    out: list[Violation] = []
    readme = PROMPTS_DIR / "README.md"
    if not readme.is_file():
        return [Violation("README.md", 0, "missing", "prompts/README.md 不存在")]

    sys.path.insert(0, str(ROOT))
    try:
        from miruku.agent.prompts import PROMPT_VERSION
    except ImportError as exc:                          # 版本常量缺失也算违规
        return [Violation("prompts.py", 0, "no-version", f"无法读取 PROMPT_VERSION：{exc}")]

    if not re.fullmatch(r"\d+\.\d+\.\d+", PROMPT_VERSION):
        return [Violation("prompts.py", 0, "bad-version",
                          f"PROMPT_VERSION 应是 semver：{PROMPT_VERSION}")]

    readme_version = ""
    for line in _lines(readme):
        if not line.startswith("| `"):
            continue
        cells = re.findall(r"`([^`]+)`", line)
        if cells and re.fullmatch(r"\d+\.\d+\.\d+", cells[0]):
            readme_version = cells[0]
            break
    if not readme_version:
        out.append(Violation("README.md", 0, "no-version-table",
                             "缺少版本表：加一行 | `版本` | 改动 | 日期 | 再改提示词"))
    elif readme_version != PROMPT_VERSION:
        out.append(Violation("README.md", 0, "version-mismatch",
                             f"README 版本表 `{readme_version}` ≠ PROMPT_VERSION `{PROMPT_VERSION}`"))
    if verbose:
        print(f"PROMPT_VERSION = {PROMPT_VERSION}  (README: {readme_version or '未列版本表'})")
    return out


def run(verbose: bool = False) -> list[Violation]:
    violations: list[Violation] = []
    for name in LAYERS:
        violations.extend(check_layer(PROMPTS_DIR / name))
    violations.extend(check_version(verbose=verbose))
    return violations


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    violations = run(verbose=args.verbose)
    total_bytes = 0
    for name in LAYERS:
        p = PROMPTS_DIR / name
        if p.is_file():
            size = p.stat().st_size
            total_bytes += size
            print(f"  {name:<16} {size:>6} B  {len(_lines(p)):>3} 行")
    print(f"  {'合计':<16} {total_bytes:>6} B")

    if violations:
        print(f"\nFAIL：{len(violations)} 处违规")
        for v in violations:
            print(f"  {v}")
        return 1
    print("\nPASS：提示词检查通过（0 违规）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
