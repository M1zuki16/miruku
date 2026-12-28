"""system prompt 四层拼装：读 `prompts/10-persona.md` 等四个文件，插入运行时事实。

保证：层序固定 L1 人设 → L2 任务 → L3 工具 → L4 格式；缺文件的层按空串跳过，不留下多余空行；
运行时事实（服务地区、数据版本、库内规模、快照日期、Rating 口径）每次从配置重算，不写死在文本里。
不负责：不改写层内文字、不截断、不校验语气。层内容的改法见 `docs/prompting.md`。

分层按「变更频率 × 验证方式」切，不按主题切：同层用同一种方式验证，改一层不会牵动另一层。

与早期外部转写稿的差异（保留这些差异，不是遗留）：
- 删掉两张内联定数表（15.0 / 14.9 清单）与 8 处硬编码校准数字：数字只由工具给，写进提示词
  就会在换快照后变成错的；
- 删掉「本次检索到 N 张，可能不完整」这类兜底话术：结构化查询返回的就是全量；
- 合并重复 3 遍的硬规则，每条只留一处。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

LAYER_FILES = {
    "L1": "10-persona.md",
    "L2": "20-tasks.md",
    "L3": "30-tools.md",
    "L4": "40-format.md",
}

#: 提示词版本：改了四层文本就升。`scripts/check_prompt_contract.py` 校验它是 semver。
PROMPT_VERSION = "1.0.10"


@dataclass(frozen=True)
class RuntimeFacts:
    current_version: str
    song_count: int
    sheet_count: int
    data_snapshot: str
    region_label: str = ""
    ap_bonus: bool = True
    b15_include_previous: int = 1

    def render(self) -> str:
        """渲染成一段「运行时事实」，拼在四层之后，并声明它优先于模型记忆。"""
        ap_text = "AP 单曲 Rating +1" if self.ap_bonus else "当前口径 AP 不额外加分"
        b15_text = "当前版本" if self.b15_include_previous == 0 else f"当前版本 + 前 {self.b15_include_previous} 个版本"
        region = f"- 服务地区/版本：{self.region_label}\n" if self.region_label else ""
        return (
            "## 运行时事实（由程序注入，优先级高于模型记忆）\n"
            f"{region}"
            f"- 数据版本（日服）：{self.current_version}\n"
            f"- 全库规模：{self.song_count} 首乐曲 / {self.sheet_count} 张谱面\n"
            f"- 数据快照：{self.data_snapshot}\n"
            f"- Rating 口径：B15 取「{b15_text}」新增谱面；{ap_text}\n"
            "- 以上数字来自本地数据库，回答涉及规模/版本时必须以此为准；"
            "被问版本时先区分「国服版本」与「数据（日服）版本」，不要混着说。\n"
        )


def load_layers(prompt_dir: Path) -> dict[str, str]:
    """按 `LAYER_FILES` 读四层文本，缺文件的那层给空串（不报错，便于只装一份层跑测试）。"""
    layers: dict[str, str] = {}
    for key, filename in LAYER_FILES.items():
        path = prompt_dir / filename
        layers[key] = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    return layers


def build_system_prompt(layers: dict[str, str], facts: RuntimeFacts) -> str:
    """按固定层序拼接，空层过滤掉；层间用一个空行分隔，层内不再加空行。"""
    parts = [layers.get("L1", ""), layers.get("L2", ""), layers.get("L3", ""), layers.get("L4", ""), facts.render()]
    return "\n\n".join(p for p in parts if p)
