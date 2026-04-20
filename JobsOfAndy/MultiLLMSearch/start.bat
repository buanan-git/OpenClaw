@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"
echo [Multi-LLM-Search] Starting...
"C:\Program Files\Python312\python.exe" main.py
pause
