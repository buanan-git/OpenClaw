#!/usr/bin/env python3
# 测试BuildExecutor修复后的版本

import sys
import os
import json
sys.path.insert(0, r'D:\OpenClaw\JobsOfAndy\MultiLLMSearch\scripts')

from windows_test_agent import BuildExecutor
import traceback

print("测试BuildExecutor（修复后）...")
try:
    result = BuildExecutor.execute()
    print(f"构建结果状态: {result.get('status')}")
    print(f"构建结果错误: {result.get('error', '无错误')}")
    print(f"构建输出片段: {result.get('output', '')[:500] if result.get('output') else '无输出'}")
except Exception as e:
    print(f"错误: {type(e).__name__}: {e}")
    traceback.print_exc()