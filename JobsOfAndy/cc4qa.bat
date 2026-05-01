@echo off
setlocal
cd /d "%~dp0"
title Claude QA Instance (cc4qa)
claude --settings ".claude\settings.qa.json" %*