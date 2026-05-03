@echo off
REM cc4qa.bat - Wrapper for cc4qa.ps1
REM Usage: cc4qa

powershell -ExecutionPolicy Bypass -File "%~dp0cc4qa.ps1" %*