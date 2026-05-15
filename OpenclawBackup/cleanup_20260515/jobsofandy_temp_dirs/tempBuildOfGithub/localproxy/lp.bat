@echo off
setlocal enabledelayedexpansion

set SCRIPT_DIR=%~dp0
set PROXY_BIN=%SCRIPT_DIR%openclaw-proxy-windows.exe
set PID_FILE=%TEMP%\openclaw-proxy.pid
set LOG_FILE=%SCRIPT_DIR%proxy.log
if not defined LP_PORT set LP_PORT=8080

if "%~1"=="" goto show_help
if /i "%~1"=="help" goto show_help
if /i "%~1"=="start" goto do_start
if /i "%~1"=="stop" goto do_stop
if /i "%~1"=="restart" goto do_restart
if /i "%~1"=="run" goto do_run
if /i "%~1"=="status" goto do_status
if /i "%~1"=="logs" goto do_logs
if /i "%~1"=="log" goto do_logs
if /i "%~1"=="tail" goto do_tail
if /i "%~1"=="test" goto do_test
if /i "%~1"=="normal" goto do_scenario
if /i "%~1"=="mock" goto do_scenario
if /i "%~1"=="fail" goto do_scenario
if /i "%~1"=="timeout" goto do_scenario
if /i "%~1"=="page" goto do_scenario
echo [ERROR] Unknown command: %~1
goto show_help

:do_start
set OPENCLAW_CONFIG=%SCRIPT_DIR%config\config.json
echo [INFO] Starting proxy (port: %LP_PORT%)...
start /B "" "%PROXY_BIN%" > "%LOG_FILE%" 2>&1
timeout /t 3 /nobreak > /dev/null
curl -s "http://127.0.0.1:%LP_PORT%/health" > /dev/null 2>&1
if not errorlevel 1 (
    echo [OK] Proxy started successfully
    curl -s "http://127.0.0.1:%LP_PORT%/health"
) else (
    echo [ERROR] Start failed, check log: %LOG_FILE%
)
goto :eof

:do_stop
echo [INFO] Stopping proxy...
taskkill /F /IM openclaw-proxy-windows.exe > nul 2>&1
if not errorlevel 1 (
    echo [OK] Proxy stopped
) else (
    echo [WARN] Proxy not running
)
goto :eof

:do_restart
call "%~f0" stop
timeout /t 2 /nobreak > /dev/null
call "%~f0" start
goto :eof

:do_run
echo [INFO] Running proxy in foreground (Ctrl+C to exit)...
set OPENCLAW_CONFIG=%SCRIPT_DIR%config\config.json
"%PROXY_BIN%"
goto :eof

:do_status
curl -s "http://127.0.0.1:%LP_PORT%/health" > /dev/null 2>&1
if errorlevel 1 (
    echo [STOPPED] Proxy not running
    exit /b 1
)
echo [RUNNING] Port: %LP_PORT%
curl -s "http://127.0.0.1:%LP_PORT%/health"
echo.
echo Scenario:
curl -s "http://127.0.0.1:%LP_PORT%/scenario" 2>/dev/null | python -c "import json,sys;d=json.load(sys.stdin);c=d.get('current','?');n=d.get('scenarios',{}).get(c,{}).get('name','');print(f'  Current: {c} - {n}')" 2>/dev/null
goto :eof

:do_logs
if exist "%LOG_FILE%" (
    echo [INFO] Log file: %LOG_FILE%
    type "%LOG_FILE%" | more
) else (
    echo [WARN] Log file not found
)
goto :eof

:do_tail
if exist "%LOG_FILE%" (
    powershell -NoProfile -Command "Get-Content '%LOG_FILE%' -Tail 50"
) else (
    echo [WARN] Log file not found
)
goto :eof

:do_test
echo [INFO] Testing connection...
echo --- /health ---
curl -s "http://127.0.0.1:%LP_PORT%/health"
echo.
echo --- /v1/models ---
curl -s "http://127.0.0.1:%LP_PORT%/v1/models"
echo.
goto :eof

:do_scenario
echo [INFO] Switching scenario: %~1
curl -s -X POST "http://127.0.0.1:%LP_PORT%/scenario" -H "Content-Type: application/json" -d "{\"scenario\": \"%~1\"}"
echo.
goto :eof

:show_help
echo OpenClaw Proxy Manager
echo.
echo Usage: lp [command]
echo.
echo Commands:
echo   start     Start proxy in background
echo   stop      Stop proxy
echo   restart   Restart proxy
echo   run       Run in foreground (debug)
echo   status    Show status and scenario
echo   logs      View log file
echo   tail      Show last 50 lines of log
echo   test      Test API connectivity
echo.
echo Scenarios:
echo   normal    API forwarding
echo   mock      Mock response
echo   fail      Failure (503)
echo   timeout   Timeout (408)
echo   page      Browser automation
echo.
echo Environment:
echo   LP_PORT   Port number (default 8080)
goto :eof
