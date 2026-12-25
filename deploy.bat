@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================
echo   ABB 一键部署
echo ============================================
echo.

:: ---- 1. 找 python ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [X] 没找到 Python。请先安装 Python 3.10+，安装时勾选 Add python.exe to PATH
  echo     下载: https://www.python.org/downloads/
  pause
  exit /b 1
)
echo [1/4] 使用 Python:
%PY% --version

:: ---- 2. 虚拟环境 ----
if not exist ".venv\Scripts\python.exe" (
  echo [2/4] 创建虚拟环境 .venv ...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [X] 创建虚拟环境失败
    pause
    exit /b 1
  )
) else (
  echo [2/4] 虚拟环境已存在，跳过
)
set "VPY=%~dp0.venv\Scripts\python.exe"

:: ---- 3. 依赖 ----
echo [3/4] 依赖 ... 纯标准库，无需安装
if exist "requirements.txt" (
  "%VPY%" -m pip install -r requirements.txt
)

:: ---- 4. 配置检查 ----
echo [4/4] 配置检查 ...
if not exist "data\.initialized" (
  echo   首次运行：浏览器打开后会进入 配置向导（账号密码 -^> 模型 -^> 实例名）。
) else (
  echo   已初始化。
)

echo.
echo 启动 ABB，浏览器: http://127.0.0.1:8090
start "" "http://127.0.0.1:8090"
"%VPY%" -m aoa.server
if errorlevel 1 (
  echo.
  echo [X] 启动失败，请查看上面的报错。
  pause
  exit /b 1
)
