@echo off
chcp 65001 > nul
echo ================================================
echo MultiLLMSearch 发布包合并工具
echo ================================================
echo.
echo 此脚本将自动合并分卷文件为完整 zip
echo.

cd /d "%~dp0"

echo 检查 Windows 分卷...
if exist "MultiLLMSearch_v1.0.0_windows.z01" (
    echo 合并 Windows 分卷...
    copy /b MultiLLMSearch_v1.0.0_windows.z01+MultiLLMSearch_v1.0.0_windows.z02+MultiLLMSearch_v1.0.0_windows.z03+MultiLLMSearch_v1.0.0_windows.z04 MultiLLMSearch_v1.0.0_windows.zip > nul
    echo   完成: MultiLLMSearch_v1.0.0_windows.zip
) else (
    echo   未找到 Windows 分卷
)

echo.
echo 检查 Linux 分卷...
if exist "MultiLLMSearch_v1.0.0_linux.z01" (
    echo 合并 Linux 分卷...
    copy /b MultiLLMSearch_v1.0.0_linux.z01+MultiLLMSearch_v1.0.0_linux.z02+MultiLLMSearch_v1.0.0_linux.z03+MultiLLMSearch_v1.0.0_linux.z04+MultiLLMSearch_v1.0.0_linux.z05+MultiLLMSearch_v1.0.0_linux.z06+MultiLLMSearch_v1.0.0_linux.z07 MultiLLMSearch_v1.0.0_linux.zip > nul
    echo   完成: MultiLLMSearch_v1.0.0_linux.zip
) else (
    echo   未找到 Linux 分卷
)

echo.
echo ================================================
echo 合并完成！现在可以解压使用。
echo ================================================
pause
