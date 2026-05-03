#!/bin/bash
echo "================================================"
echo "MultiLLMSearch 发布包合并工具"
echo "================================================"
echo ""
echo "此脚本将自动合并分卷文件为完整 zip"
echo ""

cd "$(dirname "$0")"

echo "检查 Windows 分卷..."
if [ -f "MultiLLMSearch_v1.0.0_windows.z01" ]; then
    echo "合并 Windows 分卷..."
    cat MultiLLMSearch_v1.0.0_windows.z* > MultiLLMSearch_v1.0.0_windows.zip
    echo "  完成: MultiLLMSearch_v1.0.0_windows.zip"
else
    echo "  未找到 Windows 分卷"
fi

echo ""
echo "检查 Linux 分卷..."
if [ -f "MultiLLMSearch_v1.0.0_linux.z01" ]; then
    echo "合并 Linux 分卷..."
    cat MultiLLMSearch_v1.0.0_linux.z* > MultiLLMSearch_v1.0.0_linux.zip
    echo "  完成: MultiLLMSearch_v1.0.0_linux.zip"
else
    echo "  未找到 Linux 分卷"
fi

echo ""
echo "================================================"
echo "合并完成！现在可以解压使用。"
echo "================================================"
