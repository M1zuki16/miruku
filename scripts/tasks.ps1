# 咪璐库 · Windows 任务入口（Makefile 的等价物，不需要安装 make）
#
# 用法（PowerShell，在本仓库根目录）：
#   .\scripts\tasks.ps1 test
#   .\scripts\tasks.ps1 check
#   .\scripts\tasks.ps1 clean
# 若执行策略拦截 .ps1：
#   powershell -ExecutionPolicy Bypass -File .\scripts\tasks.ps1 test
#
# 目标与 Makefile 一一对应；新增目标时两边一起改，并在 README「命令」表登记。

# 编码：本文件必须带 UTF-8 BOM。
# 原因：中文 Windows 上的 PowerShell 5.1 会把无 BOM 的 .ps1 按 GBK 读，中文里的字节被吃进引号，
# 报 TerminatorExpectedAtEndOfString（2026-12-10 加 baseline 目标时踩到，start.ps1 一直有 BOM）。
# 规则写在 docs/conventions.md §4.6，tests/unit/test_ps1_encoding.py 守着。

param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'install', 'data', 'data-online', 'test', 'cov', 'baseline', 'run', 'api', 'eval', 'eval-replay', 'lint', 'check', 'clean')]
    [string]$Task = 'help'
)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

switch ($Task) {
    'help' {
        Write-Host 'tasks.ps1 目标（等价 make 目标）：'
        Write-Host '  install      uv sync'
        Write-Host '  data         从自有种子恢复数据集（bootstrap_data --verify）'
        Write-Host '  data-online  在线抓 dxdata'
        Write-Host '  test         pytest（基线见 README §7）'
        Write-Host '  cov          pytest + 覆盖率（--cov=miruku）'
        Write-Host '  baseline     文档基线 vs 实测（passed / skipped 逐项比对）'
        Write-Host '  run          CLI 交互'
        Write-Host '  api          uvicorn 127.0.0.1:8000'
        Write-Host '  eval         真模型全量评测'
        Write-Host '  eval-replay  回放自检（期望 83/83）'
        Write-Host '  lint         ruff check（E4,E7,E9,F,I,UP,B,SIM,BLE,RUF，0 error）'
        Write-Host '  check        配置一致性 + 导入冒烟'
        Write-Host '  clean        清 __pycache__/.pytest_cache'
    }
    'install' { uv sync }
    'data' { uv run python scripts/bootstrap_data.py --verify }
    'data-online' { uv run python scripts/fetch_data.py }
    'test' { uv run pytest }
    'cov' { uv run pytest --cov=miruku --cov-report=term-missing }
    'baseline' { uv run python scripts/check_test_baseline.py --verbose }
    'run' { uv run miruku chat }
    'api' { uv run uvicorn miruku.api.main:app --host 127.0.0.1 --port 8000 }
    'eval' { uv run miruku eval --run }
    'eval-replay' { uv run miruku eval --run --replay }
    'lint' { uv run ruff check . }
    'check' {
        uv run python scripts/check_env_example.py
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        uv run python -c "import miruku.app, miruku.agent.tools, miruku.store.db, miruku.api.main"
    }
    'clean' { uv run python scripts/clean.py }
}
