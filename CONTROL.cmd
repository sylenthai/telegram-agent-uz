@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "dir=%LOCALAPPDATA%\TelegramAgentUZ"
if not exist "%dir%" mkdir "%dir%"
if exist "%dir%\status.txt" type "%dir%\status.txt"
echo.
echo 1. Shaxsiy Telegram va Flash kalitlarini sozlash
echo 2. Avtojavoblarni to'xtatish
echo 3. Fon rejimini davom ettirish
echo 4. Chiqish
choice /c 1234 /n
if errorlevel 4 exit /b
if errorlevel 3 goto resume
if errorlevel 2 goto stop
type nul > "%dir%\paused"
timeout /t 7 /nobreak >nul
call START.cmd --flash --setup --reset
if errorlevel 1 exit /b 1
:resume
if exist "%dir%\paused" del "%dir%\paused"
start "" /b ".venv\Scripts\pythonw.exe" watch.py
echo Fon rejimi yoqildi.
pause
exit /b
:stop
type nul > "%dir%\paused"
echo Pauza yoqildi.
pause
