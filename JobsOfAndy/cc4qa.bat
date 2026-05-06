@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8

title Claude QA Instance (cc4qa)

:: launcher: detect same-role old processes, ask user F/K/S
python .claude\sync\claude_launcher.py --role qa --settings ".claude\settings.local.qa.json"
if %ERRORLEVEL% EQU 1 (
    :: F mode: focused old process, skip new instance
    goto :eof
)

:: start new instance
claude --settings ".claude\settings.local.qa.json" %*