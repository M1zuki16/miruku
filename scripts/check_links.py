"""检查仓库内 Markdown 的相对链接能否解析。

规则：只查内联链接与图片；跳过 `http(s)://`、`mailto:`、纯锚点、绝对路径与代码块内容；
      `target` 可带 `#anchor`，只校验文件或目录是否存在。
前置与产物：只读，不写盘。
幂等：只读。
失败：有死链退出码 1；`--verbose` 打印全部命中位置。
用法：`uv run python scripts/check_links.py [--verbose]`

"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "__pycache__", "node_modules"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def is_relative(target: str) -> bool:
    if target.startswith(("http://", "https://", "mailto:", "#", "data:")):
        return False
    return not re.match(r"^[A-Za-z]:[\\/]", target) and not target.startswith("/")


def md_files() -> list[Path]:
    out: list[Path] = []
    for path in ROOT.rglob("*.md"):
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        out.append(path)
    return sorted(out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true", help="打印每个被检查文件的链接数")
    args = parser.parse_args()

    dead: list[tuple[Path, int, str]] = []
    checked = 0
    total_links = 0
    for path in md_files():
        rel_file = path.relative_to(ROOT)
        text = path.read_text(encoding="utf-8", errors="replace")
        n = 0
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in LINK_RE.finditer(line):
                target = m.group(1)
                if not is_relative(target):
                    continue
                n += 1
                clean = target.split("#", 1)[0]
                if not clean:
                    continue
                if (path.parent / clean).resolve().exists():
                    continue
                dead.append((rel_file, lineno, target))
        checked += 1
        total_links += n
        if args.verbose:
            print(f"{rel_file}: {n} 个相对链接")

    print(f"检查 {checked} 个 Markdown 文件，{total_links} 个相对链接")
    if dead:
        print(f"FAIL：{len(dead)} 条死链")
        for rel, lineno, target in dead:
            print(f"  {rel}:{lineno} -> {target}")
        return 1
    print("PASS：0 死链")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
