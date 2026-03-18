@echo off
chcp 65001 >nul 2>nul
title WeeklyReport Tool - Build Wizard

echo ========================================
echo   WeeklyReport Tool - Build Wizard
echo ========================================
echo.

echo Select build option:
echo.
echo  [1] PyInstaller + PyArmor (Recommended)
echo      Build time: 2-5 min
echo      Protection: Medium-High
echo      Size: ~50MB
echo.
echo  [2] Nuitka Compile (Best Protection)
echo      Build time: 10-30 min
echo      Protection: Highest
echo      Size: ~100MB+
echo.
echo  [3] Portable (Embedded Python)
echo      Need download Python embed first
echo      Protection: Low
echo      Size: ~200MB+
echo.
echo  [4] View Packaging Guide
echo.
echo  [Q] Quit
echo.

set /p choice="Enter option (1/2/3/4/Q): "

if /i "%choice%"=="1" goto pyinstaller
if /i "%choice%"=="2" goto nuitka
if /i "%choice%"=="3" goto portable
if /i "%choice%"=="4" goto guide
if /i "%choice%"=="Q" goto end
goto invalid

:pyinstaller
echo.
echo ========================================
echo   Option 1: PyInstaller + PyArmor
echo ========================================
echo.

python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller>=6.3.0
)

python -c "import pyarmor" 2>nul
if errorlevel 1 (
    echo Installing PyArmor...
    pip install pyarmor>=8.3.0
)

echo.
echo Building...
python "%~dp0build_secure.py"

if errorlevel 1 (
    echo.
    echo Build FAILED. Check error messages above.
) else (
    echo.
    echo Build SUCCESS!
    echo Output: %~dp0..\release\
)

goto end

:nuitka
echo.
echo ========================================
echo   Option 2: Nuitka Compile
echo ========================================
echo.

python -c "import nuitka" 2>nul
if errorlevel 1 (
    echo Installing Nuitka...
    pip install nuitka
)

echo.
echo WARNING: Nuitka compile takes 10-30 minutes.
echo.
set /p confirm="Continue? (Y/N): "
if /i not "%confirm%"=="Y" goto end

echo.
echo Compiling...
python "%~dp0build_nuitka.py"

if errorlevel 1 (
    echo.
    echo Compile FAILED. Check error messages above.
) else (
    echo.
    echo Compile SUCCESS!
    echo Output: %~dp0..\release\
)

goto end

:portable
echo.
echo ========================================
echo   Option 3: Portable Build
echo ========================================
echo.

if not exist "%~dp0..\python\python.exe" (
    echo ERROR: Embedded Python not found.
    echo.
    echo Please download:
    echo 1. Visit: https://www.python.org/downloads/windows/
    echo 2. Download: Windows embeddable package (64-bit)
    echo 3. Extract to: %~dp0..\python\
    echo.
    goto end
)

echo Building portable version...
python "%~dp0build.py"

goto end

:guide
echo.
echo Opening packaging guide...
start "" "%~dp0PACKAGING_GUIDE.md"
goto end

:invalid
echo.
echo Invalid option. Please try again.
goto end

:end
echo.
pause
