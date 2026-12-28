@echo off
rem Switch console to UTF-8 (65001) BEFORE any non-ASCII line is parsed,
rem otherwise cmd decodes the echo text below with the OEM code page (936) and prints mojibake.
rem Keep this header ASCII-only: a Chinese byte here can swallow the next line.
chcp 65001 >nul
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
