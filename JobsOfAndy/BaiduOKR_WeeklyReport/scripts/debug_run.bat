@echo off
chcp 65001 >nul
echo ========================================
echo 周报助手 - 调试模式
echo 错误日志将保存到 error_log.txt
echo ========================================

rem 运行程序并捕获所有输出
周报助手.exe > output.log 2>&1

echo 程序已退出，退出码：%ERRORLEVEL%
echo 请查看 output.log 查看错误信息
echo ========================================
pause