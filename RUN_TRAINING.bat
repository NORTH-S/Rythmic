@echo off
cd /d "%~dp0"
echo ERO: setting up and training the model. This window can stay open; it takes about 1 hour.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0llm\run_all.ps1"
echo.
echo Finished. Status is in llm\out\status.txt
pause
