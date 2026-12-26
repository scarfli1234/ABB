@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo 还没部署过，请先运行 deploy.bat
  pause
  exit /b 1
)

echo ABB 启动中 ... 浏览器: http://127.0.0.1:8913
start "" "http://127.0.0.1:8913"
".venv\Scripts\python.exe" -m aoa.server
