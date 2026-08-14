@echo off
cd /d "%~dp0"
set "PY=C:\Users\xinsh\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
if "%DEEPSEEK_API_KEY%"=="" (
  echo [INFO] DEEPSEEK_API_KEY not set - will fall back to local template generation.
  echo [INFO] To enable DeepSeek: set DEEPSEEK_API_KEY=sk-xxxx first, then run this file again.
)
if "%DEEPSEEK_MODEL%"=="" set "DEEPSEEK_MODEL=deepseek-chat"
echo Starting ASA-RAG (DeepSeek enabled: %DEEPSEEK_API_KEY% ne "" ) at http://127.0.0.1:8015 ...
"%PY%" -m app.server
pause
