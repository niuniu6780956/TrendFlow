@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title TrendFlow - AI Model Setup - Paste Fix
if not exist ".venv\Scripts\python.exe" (
  echo 未找到项目 Python 环境，请先运行 setup.ps1 并安装 gateway 依赖。
  pause
  exit /b 1
)
set PYTHONUTF8=1
".venv\Scripts\python.exe" -m trendflow.gateway.wizard
set "setupExit=%ERRORLEVEL%"
echo.
echo 向导已结束。配置与报告已保存在项目目录中。
pause
exit /b %setupExit%
