#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试状态检测和响应
"""
import json
import time
from pathlib import Path
from datetime import datetime

SYNC_DIR = Path("/mnt/d/OpenClaw/JobsOfAndy/.claude/sync")
WINDOWS_STATUS = SYNC_DIR / "windows_status.json"
WSL_STATUS = SYNC_DIR / "wsl_status.json"

def read_status(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"读取状态文件失败 {file_path}: {e}")
        return {}

def write_status(file_path, status):
    try:
        status["timestamp"] = datetime.now().isoformat()
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(status, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"写入状态文件失败: {e}")
        return False

def main():
    print("测试状态检测...")
    windows = read_status(WINDOWS_STATUS)
    wsl = read_status(WSL_STATUS)

    print(f"Windows 状态: {windows.get('task_status')}")
    print(f"WSL 状态: {wsl.get('task_status')}")

    # 检查是否需要响应
    if windows.get('task_status') == 'test_completed':
        print("检测到 Windows 测试完成，需要启动分析修复工作")
        # 更新 WSL 状态
        new_status = wsl.copy()
        new_status.update({
            "current_task": "analyzing_test_results",
            "task_status": "in_progress",
            "last_update": f"检测到 Windows 测试完成，开始分析测试结果",
            "next_action": "分析性能日志，识别性能瓶颈",
            "shared_data": {
                "windows_test_completed_at": windows.get('timestamp'),
                "test_results": windows.get('shared_data', {}).get('test_results', {})
            }
        })
        if write_status(WSL_STATUS, new_status):
            print("已更新 WSL 状态为 analyzing_test_results")
        else:
            print("更新 WSL 状态失败")
    else:
        print("Windows 测试未完成或状态不匹配")

if __name__ == "__main__":
    main()