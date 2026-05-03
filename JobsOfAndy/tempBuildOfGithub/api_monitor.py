#!/usr/bin/env python3
"""
后台响应速率监控脚本
持续监控 API 端点响应时间，检测卡顿
"""

import os
import time
import json
import requests
from datetime import datetime

# 配置
BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://oneapi-comate.baidu-int.com")
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
LOG_FILE = "/tmp/api_monitor.log"

# 阈值
WARNING_THRESHOLD = 5.0   # 警告阈值（秒）
ERROR_THRESHOLD = 10.0    # 错误阈值（秒）
CHECK_INTERVAL = 60       # 检查间隔（秒）

def check_endpoint():
    """检查端点响应时间"""
    url = f"{BASE_URL}/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": API_KEY,
        "anthropic-version": "2023-06-01"
    }
    payload = {
        "model": "Claude Sonnet 4.6",
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 5
    }

    start = time.time()
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        elapsed = time.time() - start
        return {
            "success": resp.status_code == 200,
            "status": resp.status_code,
            "elapsed": elapsed,
            "error": None
        }
    except requests.exceptions.Timeout:
        return {"success": False, "status": 0, "elapsed": 30.0, "error": "timeout"}
    except Exception as e:
        return {"success": False, "status": 0, "elapsed": time.time() - start, "error": str(e)}

def log_result(result):
    """记录结果"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status_icon = "✅" if result["success"] else "❌"

    if result["elapsed"] >= ERROR_THRESHOLD:
        level = "ERROR"
    elif result["elapsed"] >= WARNING_THRESHOLD:
        level = "WARN"
    else:
        level = "INFO"

    msg = f"[{timestamp}] [{level}] {status_icon} status={result['status']} time={result['elapsed']:.2f}s"
    if result["error"]:
        msg += f" error={result['error']}"

    print(msg)

    # 写入日志文件
    with open(LOG_FILE, "a") as f:
        f.write(msg + "\n")

    return level

def main():
    print(f"=== API 响应监控启动 ===")
    print(f"端点: {BASE_URL}/v1/messages")
    print(f"检查间隔: {CHECK_INTERVAL}秒")
    print(f"警告阈值: {WARNING_THRESHOLD}秒")
    print(f"错误阈值: {ERROR_THRESHOLD}秒")
    print(f"日志文件: {LOG_FILE}")
    print()

    while True:
        result = check_endpoint()
        level = log_result(result)

        # 如果检测到错误，打印详细信息
        if level == "ERROR":
            print(f"⚠️ 检测到异常！请检查网络或服务状态")

        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
