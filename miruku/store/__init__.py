"""存储层：SQLite schema、dxdata 装载、补丁层、同步与只读查询。

保证：数据库是**产物**，删掉可重建（`docs/data.md §3`）；本层的写入都是幂等的，
同一份数据重复跑不会翻倍。定数优先级（水鱼 > 国服覆盖 > 日服基线）只在 `df_merge.py`
实现一次，别处不许再写一遍（`docs/conventions.md §4.1`）。

不负责：不算分（`miruku/domain/`）、不决定抓不抓数据（网络在 `miruku/adapters/`
与 `scripts/`，本层只负责落盘）、不决定给用户看什么。
"""
