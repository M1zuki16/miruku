"""用本人水鱼 b50 做端到端交叉验证。

前置：已绑定（`scripts/df_authcode_bind.py`）且 `.env` 有凭据；只查本人，请求里不带他人账号。
校验：单曲 Rating 与接口 `ra` 逐条比对；总 Rating 与接口 `rating` 比对。
      公式见 `docs/data.md §4.1` 与 `§4.3`。
产物：只打印比对结果，不写盘。
幂等：只读接口。
失败：任一格不一致即退出码非 0。
用法：`uv run python scripts/validate_b50_live.py`

"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from miruku.domain.rating import single_rating  # noqa: E402

API = "https://www.diving-fish.com/api/maimaidxprober/query/player"


def load_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def fetch_b50(qq: str) -> dict:
    body = json.dumps({"qq": qq}).encode("utf-8")
    req = urllib.request.Request(
        API,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "miruku/1.0 (+validation)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    env = load_env(ROOT / ".env")
    qq = env.get("MIRUKU_DIVINGFISH_QQ", "").strip()
    if not qq:
        print("缺少 MIRUKU_DIVINGFISH_QQ")
        return 2

    data = fetch_b50(qq)
    charts = data.get("charts", {})
    b15 = charts.get("b15", [])
    b35 = charts.get("b35", [])
    all_charts = b15 + b35
    print(f"nickname={data.get('nickname')} rating={data.get('rating')} "
          f"b15={len(b15)} b35={len(b35)}")

    bad = []
    for c in all_charts:
        ds = c.get("ds")
        ach = c.get("achievements")
        ra = c.get("ra")
        fc = (c.get("fc") or "").lower()
        if ds is None or ach is None or ra is None:
            continue
        ours = single_rating(float(ds), float(ach) / 100.0, is_ap=fc.startswith("ap"))
        if ours.total != int(ra):
            bad.append((c.get("song_id"), c.get("title"), c.get("type"),
                        ds, ach, fc, ra, ours.total, ours.formula()))

    total_ours = sum(
        single_rating(float(c["ds"]), float(c["achievements"]) / 100.0,
                      is_ap=(c.get("fc") or "").lower().startswith("ap")).total
        for c in all_charts
    )
    print(f"charts={len(all_charts)} mismatched={len(bad)}")
    if bad:
        for row in bad[:20]:
            print("  MISMATCH", row)
    print(f"total: api={data.get('rating')} ours={total_ours} "
          f"delta={int(data.get('rating', 0)) - total_ours}")
    return 0 if not bad and int(data.get("rating", 0)) == total_ours else 1


if __name__ == "__main__":
    raise SystemExit(main())
