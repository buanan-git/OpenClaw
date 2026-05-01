@echo off
setlocal
cd /d "%~dp0"
title Claude DEV Instance (cc4dev)
claude --settings ".claude\settings.shared_dev.json" %*