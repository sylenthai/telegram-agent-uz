@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" goto deps
where uv >nul 2>&1
if errorlevel 1 (
  py -3.12 -m venv .venv || goto fail
) else (
  uv venv .venv --python 3.12 || goto fail
)
:deps
".venv\Scripts\python.exe" -c "import telethon,win32crypt,win32event,win32api,PIL,cryptography" 2>nul && goto run
where uv >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
) else (
  uv pip install --python .venv\Scripts\python.exe -r requirements.txt || goto fail
)
:run
".venv\Scripts\python.exe" agent.py %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Python 3.12, internet va Telegram sozlamalarini tekshiring.
pause
exit /b 1
