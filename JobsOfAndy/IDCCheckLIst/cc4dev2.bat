@echo off
setlocal
cd /d "%~dp0.."
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

title Claude DEV2 Instance (cc4dev2)

:: launcher: detect same-role old processes, ask user F/K/S
python .claude\sync\claude_launcher.py --role dev --settings ".claude\settings.local.dev2.json"
if %ERRORLEVEL% EQU 1 (
    :: F mode: focused old process, skip new instance
    goto :eof
)

:: start new instance
claude --settings ".claude\settings.local.dev2.json" %*