@echo off
chcp 65001 >nul
cd /d "%~dp0"
".venv\Scripts\python.exe" -m trendflow.workbench.server stop
if errorlevel 1 pause
