@echo off
chcp 65001 >nul
cd /d D:\OpenClaw\JobsOfAndy\BaiduOKR_WeeklyReport\scripts
"C:\Program Files\Python312\python.exe" build_nuitka.py
pause
