@echo off
REM install_claude_commands.bat - Install cc4qa and cc4dev commands
REM Usage: install_claude_commands

echo Installing cc4qa and cc4dev commands...
echo.

powershell -ExecutionPolicy Bypass -File "%~dp0install_claude_aliases.ps1"

echo.
echo Installation complete!
echo.
echo You can now use:
echo   cc4qa     - Start Claude testing instance
echo   cc4dev    - Start Claude development instance
echo.
echo Note: You may need to restart PowerShell or run: . $PROFILE
pause