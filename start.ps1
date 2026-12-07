# 咪璐库 · Windows 一键启动（双击 start.cmd 或执行 .\start.ps1）
#
# 用法：
#   .\start.ps1                 # 默认 http://127.0.0.1:8000/
#   .\start.ps1 -Mock           # 不调用真实模型（离线演示）
#   .\start.ps1 -Port 8123      # 指定端口（被占用时自动顺延）
#   .\start.ps1 -NoBrowser      # 不自动打开浏览器
#
# 脚本会：检查 uv → uv sync → 首次运行恢复种子数据 → 启动 uvicorn → 自动打开浏览器。
# 按 Ctrl+C 停止服务。

[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$Mock,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

function Write-Step([string]$msg) { Write-Host "[咪璐库] $msg" -ForegroundColor Cyan }
function Write-Warn([string]$msg) { Write-Host "[咪璐库] $msg" -ForegroundColor Yellow }
function Fail([string]$msg) {
    Write-Host "[咪璐库] $msg" -ForegroundColor Red
    exit 1
}

function Test-PortFree([int]$p) {
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $p)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($listener) { try { $listener.Stop() } catch { } }
    }
}

# 1) 依赖工具（优先 PATH；没配 PATH 时兜底找常见安装位置）
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
    $candidates = @(
        (Join-Path $HOME '.local\bin\uv.exe'),
        (Join-Path $env:LOCALAPPDATA 'uv\uv.exe'),
        (Join-Path $HOME '.cargo\bin\uv.exe')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
    if ($candidates) {
        $env:PATH = (Split-Path -Parent $candidates[0]) + ';' + $env:PATH
        $uv = Get-Command uv -ErrorAction SilentlyContinue
    }
}
if (-not $uv) {
    Fail "未找到 uv。请先安装：https://docs.astral.sh/uv/getting-started/installation/ ，然后重新运行。"
}

# 2) 选一个空闲端口
$startPort = $Port
while (-not (Test-PortFree $Port)) {
    Write-Warn "端口 $Port 已被占用——很可能是一个没关掉的旧服务（旧进程仍按旧代码回答，页面也不会提示版本）。"
    Write-Warn "已改用 $($Port + 1)；如果占用 $Port 的窗口不是你想要的，请先关掉它再运行本脚本。"
    $Port++
    if ($Port -gt $startPort + 20) {
        Fail "在 $startPort-$Port 范围内找不到可用端口，请用 -Port 指定其他端口。"
    }
}

# 3) 依赖与数据集（首次运行会自动准备，之后很快）
Write-Step "同步依赖（uv sync --frozen）…"
& uv sync --frozen
if ($LASTEXITCODE -ne 0) { Fail "依赖同步失败，请检查网络或上方的 uv 输出。" }

if (-not (Test-Path (Join-Path $Root 'data\raw\dxdata_v1_site.json'))) {
    Write-Step "首次运行：从自带种子恢复数据集（不联网）…"
    & uv run python scripts/bootstrap_data.py --verify
    if ($LASTEXITCODE -ne 0) { Fail "数据集恢复失败，请运行 uv run python scripts/bootstrap_data.py --verify 查看原因。" }
}

if ($Mock) {
    $env:MIRUKU_MOCK = '1'
    Write-Step "Mock 模式：不调用真实模型。"
}

# 4) 启动服务，并在就绪后自动打开浏览器
$url = "http://127.0.0.1:$Port/"
Write-Step "启动服务：$url"
Write-Host "  按 Ctrl+C 停止服务。" -ForegroundColor DarkGray

$browserJob = $null
if (-not $NoBrowser) {
    $browserJob = Start-Job -ArgumentList $Port -ScriptBlock {
        param([int]$p)
        for ($i = 0; $i -lt 120; $i++) {
            try {
                $resp = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/health" -f $p) -UseBasicParsing -TimeoutSec 2
                if ($resp.StatusCode -eq 200) {
                    Start-Process ("http://127.0.0.1:{0}/" -f $p)
                    return
                }
            } catch { }
            Start-Sleep -Milliseconds 500
        }
    } | Select-Object -First 1
}

try {
    & uv run uvicorn miruku.api.main:app --host 127.0.0.1 --port $Port
} finally {
    if ($browserJob) {
        Stop-Job -Job $browserJob -ErrorAction SilentlyContinue
        Remove-Job -Job $browserJob -Force -ErrorAction SilentlyContinue
    }
    Write-Host ""
    Write-Host "[咪璐库] 服务已停止。" -ForegroundColor DarkGray
}
