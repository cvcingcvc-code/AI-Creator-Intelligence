@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto deps
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3.12 -m venv .venv
if not errorlevel 1 goto deps
:fallback
python -m venv .venv
if errorlevel 1 goto fail
:deps
if not exist "%PY%" goto fail
if not exist "wheels\win-lock.txt" goto online
"%PY%" -c "import sys,platform; sys.exit(0 if sys.version_info[:2]==(3,12) and platform.machine().lower() in ('amd64','x86_64') and sys.maxsize>2**32 else 1)"
if errorlevel 1 goto online
echo 正在校验并安装随包提供的 Windows 依赖...
"%PY%" -m pip install --disable-pip-version-check --no-index --find-links wheels --require-hashes -r wheels\win-lock.txt
if errorlevel 1 goto fail
goto start
:online
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail
:start
"%PY%" main.py --open
if errorlevel 1 goto fail
exit /b
:fail
echo 启动失败，请确认已安装 64 位 Python 3.12 并检查上方提示。
pause
exit /b 1
