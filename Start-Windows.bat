@echo off
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>nul
if errorlevel 1 (
  python -X utf8 wifi_demo.py %*
) else (
  py -3 -X utf8 wifi_demo.py %*
)
pause
