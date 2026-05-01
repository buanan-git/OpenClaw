#!/usr/bin/env python3
# 测试BuildExecutor错误

import sys
import os
import traceback

sys.path.insert(0, r'D:\OpenClaw\JobsOfAndy\MultiLLMSearch\scripts')

try:
    from windows_test_agent import BuildExecutor

    print("测试BuildExecutor...")
    result = BuildExecutor.execute()
    print(f"结果: {result}")
except Exception as e:
    print(f"导入或执行错误: {type(e).__name__}: {e}")
    traceback.print_exc()