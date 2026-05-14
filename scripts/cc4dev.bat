@echo off
REM cc4dev.bat - Wrapper for cc4dev.ps1
REM Usage: cc4dev

powershell -ExecutionPolicy Bypass -File "%~dp0cc4dev.ps1" %*