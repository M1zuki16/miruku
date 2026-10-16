# 包内规则语料 · 来源与许可

这个目录是运行时唯一的规则语料来源。`miruku/kb/bm25.py` 在这里建 BM25 索引，
`miruku/app.py` 建库时读这里的别名补充表，程序不读仓库外的任何目录。

## 文件清单

| 文件 | 字节 | sha256 | 用途 |
|---|---:|---|---|
| `2-收录与下架判定规则.md` | 2925 | `f4335a682d1b67227aa27f901bf61b4f9b859dfbc25c83332f8d202d637f1b26` | 收录 / 下架怎么判 |
| `3-修订说明v2.0.md` | 2857 | `758d7acd128717e794f131daa802d8dabb98fb7184f2151d95c10cef45f12e13` | B50 / AP / 等级 / 宴谱 / 牌子 |
| `5-alias_supplement.txt` | 1983 | `05ce0bea94e6ae765b2b3fc558ad5d70b6f4f9abb6d23231d2c28bc1c55e07ad` | 外号 → 标准曲名，建库时并进 `aliases` |
| `6-high_freq_qa.txt` | 2296 | `a4261e8c2091f888237ed34884d2b49c845e271fb482bbcf061f46a661d0e00d` | 高频易错点速查 |
| `7-定数14.6-15.0全表.txt` | 7243 | `fb2f9113285d4caab058267e33e7ef30bad2839e38f9c3038719bd47ea29d61f` | 14.6–15.0 定数全表 |

核对这些哈希：

```powershell
Get-ChildItem miruku/resources/kb -File | Where-Object Name -ne 'PROVENANCE.md' | ForEach-Object {
  "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
}
```

## 来源

- `2-`、`3-`、`6-` 三份是叙述性规则，按本项目的用法重写过：删掉了会过期的全库统计，
  数字一律改成"需要时问工具"；规则本身没动（收录取值含义、B50 定义、AP +1、等级枚举、宴谱、牌子）；
- `5-`、`7-` 是事实表，从官网和社区整理，数值没改过；
- 文件里的 `dsht_` / `dsng_` 开头的 ID 是字段位置的对照样例，装进索引时会脱敏，
  模型看到的文本里不会出现原始 ID。

语料文件名就是 BM25 里的 `source` 字段，改名会改变 `kb_search` 的返回和检索效果，
所以文件名保持了历史编号（2/3/5/6/7）。

## 许可

- 事实性数据（曲名、定数、别名映射）按上游事实数据使用，随包分发时保留来源；
- 叙述部分是本项目自己写的，随代码一起按 Apache-2.0 授权；
- 完整盘点见 [`docs/data.md`](../../../docs/data.md) 和 [`NOTICE`](../../../NOTICE)。

## 改内容的时候

1. 单独一个 commit，同时更新上面的哈希表；
2. 跑 `uv run pytest -o addopts="" -q` 和 `uv run miruku eval --run --replay`；
3. 动了规则语义的话，`docs/data.md` 里对应的说明也要一起改。

最后核对：v1.0.0 · 2026-12-07
