# data/seed/ · 数据种子

仓库里提交的是压缩后的数据快照，不是原始大文件。干净 clone 之后跑一次
`scripts/bootstrap_data.py`，就能在 `data/raw/` 得到和开发机一样的数据，全程不联网。

| 文件 | 说明 |
|---|---|
| `dxdata.json.gz` | 曲库与谱面快照（gzip，`mtime=0`，同输入同字节） |
| `alt_maidata.json.gz` | 国服曲库（来源 CrazyKidCN），没有它 `cn_songs` 是空的 |
| `seed.lock` | 每个条目的 target / source / sha256 / 条数，外加生成器版本与生成时间 |

## 怎么用

```powershell
uv run python scripts/bootstrap_data.py                    # 解压到 data/raw/，已存在且一致就跳过
uv run python scripts/bootstrap_data.py --verify           # 解压完顺便跑数据自检
uv run python scripts/bootstrap_data.py --only dxdata.json.gz
uv run python scripts/make_seed.py --check                 # 只校验种子和 lock 自洽
```

`bootstrap_data.py` 会先校验完所有条目再写盘，中途失败不会留下半新半旧的数据目录；
每个文件先写 `.part` 再 `os.replace`，中断也不会出现半截 JSON。

## 当前内容

以 `seed.lock` 为准：

| 条目 | 解压到 | 规模 |
|---|---|---|
| `dxdata.json.gz` | `data/raw/dxdata_v1_site.json` | 1,817 曲 / 7,455 谱 / 2,095 别名 / 28 版本 / 21 标签 |
| `alt_maidata.json.gz` | `data/raw/alt_maidata.json` | 1,306 曲 |

曲库来自官网 v1 快照（`updatedAt` 2026-12-04）。

## 数据刷新之后

```powershell
uv run python scripts/fetch_data_site.py     # 抓官网快照（要联网）
uv run python scripts/fetch_alt_dataset.py   # 抓国服曲库
uv run python scripts/make_seed.py           # 重新压缩并重写 seed.lock
uv run python scripts/make_seed.py --check
uv run python scripts/verify_dataset.py      # 末行应当是 PASS
git add data/seed                            # 种子和 lock 要一起提交
```

换了种子等于换了数据，README 和工具返回值里的数字都要跟着对一遍，评测也要重跑。
`make_seed.py` 只做格式转换和校验，不改任何数值。

## 许可

曲名、定数、物量、收录这些是事实性数据，随仓库分发时保留来源说明；
详细出处和分发边界见 [`docs/data.md`](../../docs/data.md) 和 [`NOTICE`](../../NOTICE)。

最后核对：v1.0.0 · 2026-12-07
