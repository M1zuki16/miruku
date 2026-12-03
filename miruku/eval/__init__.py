"""回归评测：逐条跑 golden 用例，按 checks 判分并出报告。

分两层：
- `judge.py`   纯函数判分，可单测、可离线
- `runner.py`  跑用例（真模型 / 回放后端）、汇总、写报告

判分只判机器可判的部分，文风留给人工；没有可核对断言的用例一律 fail。
"""

from .judge import Verdict, judge_text
from .runner import CaseResult, load_cases, run_all, write_report

__all__ = ["CaseResult", "Verdict", "judge_text", "load_cases", "run_all", "write_report"]
