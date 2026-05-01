#!/usr/bin/env python3
"""
快速DB平台性能测试
"""

import urllib.request
import urllib.error
import json
import time
import sys

BASE_URL = "http://localhost:8082"

def send_request(endpoint, data=None, method="GET"):
    url = f"{BASE_URL}{endpoint}"
    req_data = None
    headers = {}

    if data is not None:
        req_data = json.dumps(data).encode('utf-8')
        headers = {'Content-Type': 'application/json'}

    req = urllib.request.Request(url, data=req_data, headers=headers, method=method)

    try:
        resp = urllib.request.urlopen(req, timeout=30)
        return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            error_body = e.read().decode('utf-8')
            return {"error": f"HTTP {e.code}: {error_body}"}
        except:
            return {"error": f"HTTP {e.code}"}
    except Exception as e:
        return {"error": str(e)}

def main():
    print("快速DB平台性能测试")
    print("="*50)

    # 测试DB平台
    prompt = "简述人工智能的发展历程"
    data = {
        "prompt": prompt,
        "platforms": ["DB"],
        "agg_platform": "BO"
    }

    # 发送请求
    print(f"发送请求到DB平台: {prompt[:50]}...")
    request_start = time.time()
    result = send_request("/api/search", data, "POST")
    request_time = time.time() - request_start

    if "error" in result:
        print(f"请求失败: {result['error']}")
        return False

    search_id = result.get("search_id")
    if not search_id:
        print("未获取到search_id")
        return False

    print(f"请求成功, search_id: {search_id}, 请求时间: {request_time:.1f}s")

    # 等待结果（最多180秒）
    print("等待结果...")
    wait_start = time.time()
    timeout = 180
    elapsed = 0

    while elapsed < timeout:
        result = send_request(f"/api/result?id={search_id}")
        if "error" in result:
            print(f"查询结果失败: {result['error']}")
            break

        # 检查DB平台状态
        db_result = result.get("results", {}).get("DB", {})
        status = db_result.get("status")
        platform_elapsed = db_result.get("elapsed", 0)

        if status == "done":
            wait_time = time.time() - wait_start
            total_time = request_time + wait_time
            print(f"✅ DB平台测试成功!")
            print(f"   总耗时: {total_time:.1f}s (请求: {request_time:.1f}s, 等待: {wait_time:.1f}s)")
            print(f"   平台报告耗时: {platform_elapsed}s")
            print(f"   响应长度: {len(db_result.get('content', ''))} 字符")

            # 保存结果
            with open("db_test_result.json", "w", encoding="utf-8") as f:
                json.dump({
                    "platform": "DB",
                    "success": True,
                    "total_time": total_time,
                    "request_time": request_time,
                    "wait_time": wait_time,
                    "platform_elapsed": platform_elapsed,
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
                }, f, indent=2)
            return True
        elif status == "error":
            wait_time = time.time() - wait_start
            print(f"❌ DB平台失败: {db_result.get('error', '未知错误')}")
            print(f"   耗时: {wait_time:.1f}s")
            return False

        time.sleep(2)
        elapsed = time.time() - wait_start
        print(f"  等待中... {elapsed:.0f}s")

    print(f"❌ 超时 ({timeout}s)")
    return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)