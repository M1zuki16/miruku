"""视频检索关键词：`video_query` 工具的纯函数实现。

保证：只生成检索词和一个 B 站搜索链接，不发请求、不解析页面，同样输入永远同样输出。
`url` 里的关键词用 `quote(..., safe="")` 全量转义，曲名带 `&`、`#` 时链接不会被截断。

不负责：不判断视频存不存在、不给结果排序 —— 命中率取决于各 up 主的标题，这里改不了。

下面几条是实测结论，别按直觉改：
- 曲名原文命中率最高；加 maimai 前缀可排除其他游戏的同名曲；
- 不要往主关键词塞类型词（手元/谱面确认）——实测反而更差；
- 社区玩梗别名不能当检索词（B 站标题基本不用）。
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class VideoQuery:
    """5 个候选检索词。字段顺序与 `text()` 的行顺序一致。"""

    primary: str
    fallback: str
    short: str
    typed: str
    url: str

    def text(self) -> str:
        return (
            f"primary: {self.primary}\n"
            f"fallback: {self.fallback}\n"
            f"short: {self.short}\n"
            f"typed: {self.typed}\n"
            f"url: {self.url}"
        )


def _join(*parts: str) -> str:
    # 去空白后丢掉空段再拼：不会留下双空格，也不会拼出以空格开头的词。
    return " ".join(p for p in (x.strip() for x in parts) if p)


def build_video_query(
    song: str = "", nickname: str = "", difficulty: str = "", kind: str = ""
) -> VideoQuery:
    """生成 5 行检索词（primary/fallback/short/typed/url）。

    曲名为空时用昵称顶上；两者都空也不报错，只是会退化成 `maimai` 这种泛词 ——
    调用方应在更外层先挡住空输入，不要指望这里给出有意义的词。
    """
    song = (song or "").strip()
    nickname = (nickname or "").strip()
    difficulty = (difficulty or "").strip()
    kind = (kind or "").strip()
    base = song or nickname

    primary = _join("maimai", base)
    fallback = base
    short = _join("maimai", nickname) if nickname else _join("maimai", base)
    typed = _join("maimai", base, difficulty, kind)
    # primary 保持「曲名 + maimai」（实测命中率最高，类型词反而更差），
    # 但**兜底搜索链接**用 typed：全部无结果时用户手点，带难度/类型更有用。
    url = "https://search.bilibili.com/all?keyword=" + quote(typed or primary, safe="")
    return VideoQuery(primary=primary, fallback=fallback, short=short, typed=typed, url=url)


def query_sequence(q: VideoQuery) -> list[str]:
    """按既有检索顺序返回 primary → fallback → short → typed。

    四个词都无结果时由调用方把 `url` 给用户手点，本函数不返回 `url`。
    除第一个候选外，纯 `maimai` 会被丢掉：空输入时几个变体会一起退化成同一个泛词，
    连搜四遍没有意义。第一个候选不论是什么都留着，否则真的会得到空序列。
    """
    out: list[str] = []
    for k in (q.primary, q.fallback, q.short, q.typed):
        if k and k not in out and (not out or k != "maimai"):
            out.append(k)
    return out
