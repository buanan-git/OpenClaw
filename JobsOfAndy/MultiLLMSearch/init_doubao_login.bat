@echo off
chcp 65001 >nul 2>&1
title 豆包测试 - 初始化登录

REM ==========================================
REM  init_doubao_login.bat — 首次运行初始化
REM  启动专用 Chrome 实例打开豆包登录页，
REM  登录完成后按回车继续（保存状态）
REM ==========================================

cd /d "%~dp0"

echo ============================================================
echo   豆包(DB)平台测试初始化 - 首次登录
echo ============================================================
echo.
echo   此脚本会启动一个专用 Chrome 实例打开豆包登录页
echo   请在浏览器中完成登录，然后回到此窗口按回车
echo   登录后 Chrome 保持运行，后续测试可直接复用
echo.

REM 启动专用 Chrome 实例（独立 user-data-dir）
set CHROME_DATA=%~dp0chrome_data_DB_test
set CDP_PORT=9260

echo [启动] Chrome 调试端口: %CDP_PORT%
echo [启动] 数据目录: %CHROME_DATA%
echo.

start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" ^
    --remote-debugging-port=%CDP_PORT% ^
    --user-data-dir="%CHROME_DATA%" ^
    --no-first-run ^
    --no-default-browser-check ^
    "https://www.doubao.com/chat"

echo [等待] Chrome 已启动，请在浏览器中登录豆包
echo [提示] 登录方式：手机号/扫码/账号密码
echo.

pause

REM 登录完成后，保存 state 文件
echo.
echo [保存] 写入浏览器状态...

REM 通过 Python 获取 Chrome PID 并保存 state
py -c "import json,subprocess,os; pid=None; r=subprocess.run('netstat -ano',capture_output=True,text=True,shell=True); [exec('pid=int(line.split()[-1])') for line in r.stdout.splitlines() if ':%CDP_PORT%' in line and 'LISTENING' in line]; state={'cdp_port':%CDP_PORT%,'pid':pid}; os.makedirs('config',exist_ok=True); json.dump(state,open(r'config\browser_state_DB_test.json','w')); print(f'[OK] 状态已保存: port={state[\"cdp_port\"]}, pid={state[\"pid\"]}')" 2>&1

echo.
echo [完成] 初始化成功！现在可以运行 test_doubao.bat 进行测试
echo.
pause
