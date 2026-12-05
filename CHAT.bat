@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title ERO coach - local model test
.venv\Scripts\python.exe -m llm.chat
pause
