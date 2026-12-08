# data/wiki/ · 百科快照

给 `kb_search(scope="wiki")` 用的背景语料：系列沿革、术语、机制、国服差异这类
不会一分钟变一次的东西。

**这里的数据不参与算分**。定数、物量、收录、Rating、规模这些数值一律以数据库和工具为准，
百科只用来解释"这是什么"，引用时要写出处。

## 收录了哪些

| 文件 | 页面 | 许可 |
|---|---|---|
| `moegirl-maimai-series.md` | 萌娘百科《Maimai系列》 | CC BY-NC-SA 4.0 |
| `moegirl-wumengdx.md` | 萌娘百科《Maimai系列/舞萌DX》 | CC BY-NC-SA 4.0 |
| `maimai-fandom-zh.md` | Fandom《Maimai中文 维基》首页 | CC BY-SA 3.0 |

抓的时候 `moegirl.uk` 镜像内容偏旧（还写着 PRiSM PLUS），`mobile.moegirl.org.cn` 有 Cloudflare
人机验证，所以两份萌娘百科改从官方 `zh.moegirl.org.cn` 的同一页面取。
Fandom 那个地址实际重定向到 wiki 首页，内容里有追加曲和期间限定活动，时效性强，只当索引看。

## 在情报分层里的位置

这几份快照是 `web_search` 的**第三方层**：工具返回里的 `background` 字段只给出处、许可与抓取日期，
不冒充最新情报。版本 / 新曲 / 活动的事实来源是官方层（两个 B 站官号、maimai 官方情报站），
冲突以官方为准；引用这里的内容要标「第三方，未核实」。口径见 [`docs/data.md §2.3`](../../docs/data.md)。
每个快照头部的「使用边界」横幅也按这条写。

## 为什么存快照而不是运行时抓

这几个站点对本机来说都不好直接抓：Fandom 的域名解析被拦，萌娘百科的域名要过 Cloudflare，
命令行拿到的只有挑战页。项目不打算为了这个引入无头浏览器，所以用真实浏览器打开页面、
手动导出一次，存成快照。和 `data/seed/` 是一个思路：可复现比"永远最新"重要。

`SOURCES.json` 记了每个文件的页面地址、抓取日期、字符数和 sha256，`miruku/kb/wiki.py`
只收清单里有的文件。本 README 和临时文件不会进索引。

## 刷新

1. 浏览器打开目标页，控制台粘贴 `scripts/wiki_capture.js`，得到 `{title,url,md}`；
2. 按脚本头部的说明下载成 `.md`，放进本目录；
3. 更新 `SOURCES.json` 的 `fetched_at`、`chars`、`sha256`
   （sha256 是最终文件的 UTF-8 字节哈希，`tests/unit/test_wiki_kb.py` 会核对）；
4. 跑 `uv run pytest tests/unit/test_wiki_kb.py -q` 和 `uv run miruku eval --run --replay`。

## 许可

萌娘百科的文本是 CC BY-NC-SA 4.0，Fandom 的是 CC BY-SA 3.0，引用和再分发时都要保留
出处与许可。本项目的代码是 Apache-2.0，管不到这些第三方文本，详见 [`NOTICE`](../../NOTICE)。

快照只是引用，不能替代官方渠道；百科和本地数据不一致时，以工具算出来的为准。

最后核对：v1.0.0 · 2026-12-08
