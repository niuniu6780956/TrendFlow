@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist frontend\dist\index.html (
  ".venv\Scripts\python.exe" -m trendflow.workbench.setup --install
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m trendflow.workbench.server start
if errorlevel 1 goto fail
exit /b 0
:fail
echo 工作台启动失败，请查看上面的错误。
pause
exit /b 1
