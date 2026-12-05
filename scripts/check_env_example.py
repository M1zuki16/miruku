"""核对 `.env.example` 与 `Settings` 是否一致。

检查项：失效键、重复键、`KEY=VALUE` 格式、`MIRUKU_MOCK` 必须为 0；
        示例没穷举的字段只提示，不算失败。
前置与产物：只读仓库内文件，不写盘。
幂等：只读，可反复跑。
失败：任一项不过退出码 1，文案点名具体键。
用法：`uv run python scripts/check_env_example.py`

"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.config import Settings  # noqa: E402

ENV_EXAMPLE = ROOT / ".env.example"
KEY_RE = re.compile(r"^(MIRUKU_[A-Z0-9_]+)=(.*)$")


def parse_example() -> tuple[dict[str, int], dict[str, str], list[str], list[str]]:
    """返回（键→首次出现的行号、键→原始值、重复键描述、格式错误行描述）。"""
    keys: dict[str, int] = {}
    values: dict[str, str] = {}
    dups: list[str] = []
    bad_lines: list[str] = []
    for lineno, raw in enumerate(ENV_EXAMPLE.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = KEY_RE.match(line)
        if not m:
            bad_lines.append(f"第 {lineno} 行不是 KEY=VALUE：{line}")
            continue
        key = m.group(1)
        if key in keys:
            dups.append(f"{key}（第 {keys[key]} 行与第 {lineno} 行重复）")
            continue
        keys[key] = lineno
        values[key] = m.group(2).strip()
    return keys, values, dups, bad_lines


def main() -> int:
    keys, values, dups, bad_lines = parse_example()
    known = {"MIRUKU_" + name.upper() for name in Settings.model_fields}

    stale = sorted(k for k in keys if k not in known)
    missing = sorted(known - set(keys))

    print(f"[1/5] 解析 {ENV_EXAMPLE.name}：{len(keys)} 个键（去重后）")
    print(f"[2/5] 与 Settings 比对：Settings 共 {len(known)} 个字段")

    failures = 0
    if stale:
        failures += 1
        print(f"  FAIL 失效键（Settings 已无此字段）：{', '.join(stale)}")
    else:
        print("  OK   无失效键（示例里每个键都能在 Settings 找到）")

    if dups:
        failures += 1
        print(f"  FAIL 重复键：{'; '.join(dups)}")
    else:
        print("  OK   无重复键")

    if bad_lines:
        failures += 1
        for msg in bad_lines:
            print(f"  FAIL {msg}")
    else:
        print("  OK   所有非注释行均为 KEY=VALUE")

    # 5) 示例默认必须走真实模型：MIRUKU_MOCK=1 会让「复制 .env.example 成 .env」的新用户一直是 mock
    mock_value = values.get("MIRUKU_MOCK")
    if mock_value is None:
        print("[3/5] 提示：示例未写 MIRUKU_MOCK（默认 False = 真实调用），允许")
    elif mock_value in {"0", "false", "False", ""}:
        print(f"[3/5] OK   MIRUKU_MOCK={mock_value}（默认真实调用模型）")
    else:
        failures += 1
        print(
            f"[3/5] FAIL MIRUKU_MOCK={mock_value}：示例默认进 mock，"
            "照 README 复制 .env 的新用户只会看到「（mock）已收到」。离线演示请用 start.ps1 -Mock / --mock。"
        )

    if missing:
        print(f"[4/5] 提示：{len(missing)} 个 Settings 字段未在示例中出现（允许，示例不穷举）")
        print(f"      {', '.join(missing)}")
    else:
        print("[4/5] 提示：Settings 字段已全部覆盖")

    print("[5/5] 结论：" + ("PASS" if failures == 0 else f"FAIL（{failures} 类问题）"))
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
