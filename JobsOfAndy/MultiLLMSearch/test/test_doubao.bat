@echo off
chcp 65001 >nul 2>&1
title 豆包(DB)平台自动化测试

REM ==========================================
REM  test_doubao.bat — Windows 下启动豆包测试
REM  参照 cc4feishu 模式，通过 Windows cmd 执行
REM ==========================================

cd /d "%~dp0"

echo [启动] 豆包(DB)平台自动化测试
echo [路径] %CD%
echo.

REM 默认快速冒烟测试，加 --full 参数可完整测试
if "%1"=="--full" (
    py test_doubao.py --verbose --timeout 180
) else if "%1"=="--custom" (
    py test_doubao.py --verbose --timeout 180 --prompt "%~2"
) else (
    py test_doubao.py --quick --verbose --timeout 180
)

echo.
pause
