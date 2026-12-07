@echo off
setlocal
cd /d "%~dp0"
echo 正在启动咪璐库...
where pwsh >nul 2>nul
if not errorlevel 1 (
  pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
)
echo.
echo 服务已停止，按任意键关闭窗口。
pause >nul
