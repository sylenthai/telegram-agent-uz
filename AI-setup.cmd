@echo off
setlocal
set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
where ollama >nul 2>&1
if errorlevel 1 (
  winget install --id Ollama.Ollama -e --source winget || goto fail
)
ollama list >nul 2>&1
if errorlevel 1 (
  start "" /min ollama serve
  timeout /t 6 >nul
)
ollama pull qwen3:4b || goto fail
echo AI tayyor. Agent oynasini yoping va START.cmd ni oching.
pause
exit /b 0
:fail
echo https://ollama.com/download/windows orqali Ollama ni tekshiring.
pause
exit /b 1
