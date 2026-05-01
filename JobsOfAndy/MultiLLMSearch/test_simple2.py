#!/usr/bin/env python3
"""简单测试验证服务是否正常工作"""

import json
import time
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8082"

def send_request(endpoint, data=None, method="GET"):
    """发送HTTP请求"""
    url = f"{BASE_URL}{endpoint}"
    try:
        if data:
            body = json.dumps(data).encode('utf-8')
            req = urllib.request.Request(url, data=body, method=method)
            req.add_header('Content-Type', 'application/json; charset=utf-8')
        else:
            req = urllib.request.Request(url, method=method)

        with urllib.request.urlopen(req, timeout=300) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        return {"error": str(e)}

def main():
    print("=== Simple API Test ===")

    # 测试1: 健康检查
    print("1. Checking service health...")
    try:
        # 尝试获取根路径
        req = urllib.request.Request(f"{BASE_URL}/")
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            if "<html" in html.lower():
                print("   [OK] Service HTML page responding")
            else:
                print("   [ERROR] Service responded but no HTML")
                return
    except Exception as e:
        print(f"   [ERROR] Service not responding: {e}")
        return

    # 测试2: 简单搜索请求
    print("2. Sending search request...")
    data = {
        "prompt": "Hello",
        "platforms": ["QW"],
        "agg_platform": "BO"
    }
    result = send_request("/api/search", data, "POST")

    if "error" in result:
        print(f"   [ERROR] Search request failed: {result['error']}")
        return

    search_id = result.get("search_id")
    if not search_id:
        print("   [ERROR] No search_id in response")
        return

    print(f"   [OK] Search ID: {search_id}")

    # 测试3: 检查结果状态
    print("3. Checking result status (waiting 30 seconds)...")
    start_time = time.time()
    timeout = 30

    while time.time() - start_time < timeout:
        time.sleep(2)
        result_check = send_request(f"/api/result?id={search_id}")

        if "error" in result_check:
            print(f"   [ERROR] Result check failed: {result_check['error']}")
            return

        if result_check.get("all_done"):
            elapsed = round(time.time() - start_time, 1)
            print(f"   [OK] Result ready in {elapsed}s")

            # 打印结果摘要
            results = result_check.get("results", {})
            print(f"   Platform results: {len(results)}")

            for platform, presult in results.items():
                status = presult.get("status")
                elapsed_time = presult.get('elapsed', 0)
                if status == "done":
                    content = presult.get("content", "")
                    print(f"     {platform}: DONE ({elapsed_time}s, {len(content)} chars)")
                else:
                    error = presult.get("error", "unknown")
                    print(f"     {platform}: ERROR: {error}")

            print("=== Test completed successfully ===")
            return

    print(f"   [ERROR] Timeout after {timeout} seconds")
    print("=== Test failed ===")

if __name__ == "__main__":
    main()