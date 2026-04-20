@echo off
chcp 65001 > nul
set PYTHONIOENCODING=utf-8
set SANDBOX_USERNAME=buanan

echo ================================================
echo MultiLLMSearch 发布 Release 页面到知识库
echo ================================================
echo.

"C:\Program Files\Python312\python.exe" "D:\OpenClaw\JobsOfAndy\MultiLLMSearch\scripts\publish_release_page.py"

echo.
echo ================================================
pause
