@echo off
REM cc4dev2.bat - Wrapper for cc4dev2.ps1
REM Usage: cc4dev2

powershell -ExecutionPolicy Bypass -File "%~dp0cc4dev2.ps1" %*
