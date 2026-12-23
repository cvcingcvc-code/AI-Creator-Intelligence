@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
)
if not exist ".venv\Scripts\python.exe" goto fail
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto fail
".venv\Scripts\python.exe" main.py --open
if errorlevel 1 goto fail
exit /b
:fail
echo 启动失败，请确认安装 Python 3.12 并检查上方错误信息。
pause
exit /b 1
