@echo off
chcp 65001 >nul
title 周报自动化工具 - 依赖安装

echo ========================================
echo     周报自动化工具 - 依赖安装
echo ========================================
echo.

echo 正在检查Python环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)

echo 正在安装核心依赖...
python -m pip install --upgrade pip
python -m pip install playwright requests

echo 正在安装Playwright浏览器驱动...
python -m playwright install chromium

echo.
echo ========================================
echo 依赖安装完成！
echo 现在可以运行周报自动化工具了
echo ========================================
pause