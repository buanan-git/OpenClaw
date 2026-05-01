#!/usr/bin/env python3
# 测试修复后的打包流程

import sys
import os
sys.path.insert(0, r'D:\OpenClaw\JobsOfAndy\MultiLLMSearch\scripts')

from windows_test_agent import WindowsTestAgent, Path
import traceback

# 创建测试代理
agent = WindowsTestAgent()

# 处理触发文件
trigger_file = Path(r'D:\OpenClaw\JobsOfAndy\test_signals\trigger_test2.json')
try:
    agent.process_trigger_file(trigger_file)
    print("处理完成")
except Exception as e:
    print(f"错误: {type(e).__name__}: {e}")
    traceback.print_exc()