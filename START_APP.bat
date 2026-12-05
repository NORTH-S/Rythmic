@echo off
cd /d "%~dp0"
title Rythmic app - keep this window open
set PYTHONIOENCODING=utf-8
where ollama >nul 2>nul && (ollama list >nul 2>nul || start "" /min ollama serve)
timeout /t 3 >nul
.venv\Scripts\python.exe app\server.py
pause
