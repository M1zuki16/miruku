# data/aliases/ · 别名语料

社区里叫外号的情况太多了：有人搜「垃圾桶」，有人搜「打不到90会被赶出去」，
官网数据里当然都没有。这个目录存的是一份随仓库提交的别名表，运行时只读它，不去解析任何外部文本。

## 文件

`aliases.csv`，列是 `title,alias,source,added_at,note`。

`source` 有三种：

| 值 | 来源 |
|---|---|
| `site` | 官网数据 `aliases[]` 自带的别名，这里留了一份副本 |
| `manual-2026-11-27` | 早期自己整理的别名，按曲名对齐后并进来 |
| `rules-5-alias-supplement` | 包内规则语料 `miruku/resources/kb/5-alias_supplement.txt` 里的补充 |

`added_at` 是这份数据的时间，不是生成脚本跑的时间。

## 怎么用

`miruku/app.py::ensure_db` 在空库装载时调 `miruku/store/loader.py::load_alias_corpus`：

- 两边 song id 体系不同，按曲名对齐；
- 配合 `aliases(song_id, name)` 唯一索引 `INSERT OR IGNORE`，重复装载不会膨胀；
- 曲名不做 `strip`：库里真有全角空格的曲名，去掉空格就匹配不上了。

## 怎么维护

`aliases.csv` 本身就是源头，直接改它就行：加一行、改一个别名、删掉一条，都只是数据改动。
改完把排序维持住——脚本和测试都按 `(title, alias, source)` 排序检查，乱序会报错。

`source` 列不要瞎填，三种取值各有含义（见上表）。`added_at` 写这批数据的时间，不是改文件的时间。

## 测试盯着什么

`tests/unit/test_seed_and_corpus.py` 会核对行数、来源集合、排序、按曲名对齐、幂等装载，
以及「只用仓库里的文件建库」能不能达到和开发机一样的规模。

最后核对：v1.0.0 · 2026-12-07
