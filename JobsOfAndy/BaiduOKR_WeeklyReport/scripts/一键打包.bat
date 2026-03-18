@echo off
chcp 65001 >nul
title 周报自动化工具 - 打包向导

echo ========================================
echo   周报自动化工具 - 打包向导
echo ========================================
echo.

echo 请选择打包方案：
echo.
echo  [1] PyInstaller + PyArmor (推荐，快速打包)
echo      - 打包时间: 2-5分钟
echo      - 代码保护: ⭐⭐⭐
echo      - 文件大小: ~50MB
echo.
echo  [2] Nuitka编译 (最强代码保护)
echo      - 打包时间: 10-30分钟
echo      - 代码保护: ⭐⭐⭐⭐⭐
echo      - 文件大小: ~100MB+
echo.
echo  [3] 便携版 (嵌入式Python)
echo      - 需要先下载嵌入式Python
echo      - 代码保护: ⭐⭐
echo      - 文件大小: ~200MB+
echo.
echo  [4] 查看打包指南
echo.
echo  [Q] 退出
echo.

set /p choice="请输入选项 (1/2/3/4/Q): "

if /i "%choice%"=="1" goto pyinstaller
if /i "%choice%"=="2" goto nuitka
if /i "%choice%"=="3" goto portable
if /i "%choice%"=="4" goto guide
if /i "%choice%"=="Q" goto end
goto invalid

:pyinstaller
echo.
echo ========================================
echo   方案1: PyInstaller + PyArmor 打包
echo ========================================
echo.

REM 检查依赖
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo 正在安装 PyInstaller...
    pip install pyinstaller>=6.3.0
)

python -c "import pyarmor" 2>nul
if errorlevel 1 (
    echo 正在安装 PyArmor...
    pip install pyarmor>=8.3.0
)

echo.
echo 开始打包...
python "%~dp0build_secure.py"

if errorlevel 1 (
    echo.
    echo ❌ 打包失败，请查看错误信息
) else (
    echo.
    echo ✅ 打包完成！
    echo 输出目录: %~dp0..\release\
)

goto end

:nuitka
echo.
echo ========================================
echo   方案2: Nuitka 编译
echo ========================================
echo.

REM 检查Nuitka
python -c "import nuitka" 2>nul
if errorlevel 1 (
    echo 正在安装 Nuitka...
    pip install nuitka
)

echo.
echo ⚠️ 注意: Nuitka编译需要较长时间（10-30分钟）
echo.
set /p confirm="确认开始编译? (Y/N): "
if /i not "%confirm%"=="Y" goto end

echo.
echo 开始编译...
python "%~dp0build_nuitka.py"

if errorlevel 1 (
    echo.
    echo ❌ 编译失败，请查看错误信息
) else (
    echo.
    echo ✅ 编译完成！
    echo 输出目录: %~dp0..\release\
)

goto end

:portable
echo.
echo ========================================
echo   方案3: 便携版打包
echo ========================================
echo.

if not exist "%~dp0..\python\python.exe" (
    echo ❌ 未找到嵌入式Python
    echo.
    echo 请先下载嵌入式Python:
    echo 1. 访问: https://www.python.org/downloads/windows/
    echo 2. 下载: Windows embeddable package (64-bit)
    echo 3. 解压到: %~dp0..\python\
    echo.
    goto end
)

echo 开始打包便携版...
python "%~dp0build.py"

goto end

:guide
echo.
echo 打开打包指南...
start "" "%~dp0PACKAGING_GUIDE.md"
goto end

:invalid
echo.
echo ❌ 无效选项，请重新运行
goto end

:end
echo.
pause
