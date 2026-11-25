"""日志隔离：pytest 进程里 `miruku.api` 不得挂 FileHandler。

修前 import 即挂 handler，跑一次单测就往 `data/logs/api.log` 追加夹具异常，
真实故障被淹没（实测 586 条 ERROR 里约 570 条带测试特征）。
"""

from __future__ import annotations

import logging

from miruku.api import main as api


def test_no_file_handler_under_pytest() -> None:
    """pytest 下不得存在 FileHandler，否则夹具异常会混进生产日志。"""
    logger = logging.getLogger("miruku.api")
    assert not any(isinstance(h, logging.FileHandler) for h in logger.handlers), (
        "pytest 进程不应往 data/logs/api.log 写：会把真实故障淹没在夹具异常里"
    )


def test_setup_file_log_is_idempotent_and_skipped_in_tests() -> None:
    """文件日志初始化幂等：测试下重复调用不新增 handler。"""
    before = len(logging.getLogger("miruku.api").handlers)
    api._setup_file_log()
    assert len(logging.getLogger("miruku.api").handlers) == before
