@echo off
cd /d "%~dp0"
set "PY=C:\Users\xinsh\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
echo Starting ASA-RAG at http://127.0.0.1:8015 ...
"%PY%" -m app.server
pause
