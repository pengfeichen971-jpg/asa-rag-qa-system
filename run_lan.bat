@echo off
cd /d "%~dp0"
set "PY=C:\Users\xinsh\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
set "ASA_RAG_HOST=0.0.0.0"
set "ASA_RAG_PORT=8015"
echo Starting ASA-RAG (LAN mode) ...
echo 同一局域网内的客户/同事可以访问窗口里列出的 http://IP:8015 地址
echo 首次启动如弹出 Windows 防火墙提示，请点击"允许访问"
echo.
"%PY%" -m app.server
pause
