@echo off
setlocal
cd /d "%~dp0"
echo 1. Shaxsiy Telegram akkaunti + DeepSeek Flash
echo 2. BotFather boti + DeepSeek Flash
choice /c 12 /n /m "Rejim (1/2): "
set "mode="
if errorlevel 2 set "mode=--bot"
set "reset="
if exist "%LOCALAPPDATA%\TelegramAgentUZ\deepseek.bin" (
  choice /c YN /m "Saqlangan kalitlarni almashtirasizmi?"
  if not errorlevel 2 set "reset=--reset"
)
call "%~dp0START.cmd" --flash %mode% %reset%
