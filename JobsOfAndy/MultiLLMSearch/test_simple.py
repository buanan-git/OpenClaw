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

def wait_for_result(search_id, timeout=180):
    """等待搜索完成"""
    start = time.time()
    while time.time() - start < timeout:
        result = send_request(f"/api/result?id={search_id}")
        if result.get("all_done"):
            return result
        time.sleep(2)
    return {"error": "Timeout"}

def main():
    print("=== 简单API测试 ===")

    # 测试1: 健康检查
    print("1. 检查服务健康...")
    health = send_request("/")
    if health and "<html" in str(health):
        print("   [OK] 服务HTML页面正常")
    else:
        print("   [FAIL] 服务无响应")
        return

    # 测试2: 简单搜索请求
    print("2. 发送搜索请求...")
    data = {
        "prompt": "你好",
        "platforms": ["QW"],
        "agg_platform": "BO"
    }
    result = send_request("/api/search", data, "POST")
    print(f"   响应: {result}")

    if "error" in result:
        print("   ❌ 搜索请求失败")
        return

    search_id = result.get("search_id")
    if not search_id:
        print("   ❌ 未获取到search_id")
        return

    print(f"   ✅ 搜索ID: {search_id}")

    # 测试3: 等待结果
    print("3. 等待结果（最长180秒）...")
    start_time = time.time()
    final_result = wait_for_result(search_id, timeout=180)
    elapsed = round(time.time() - start_time, 1)

    if "error" in final_result:
        print(f"   ❌ 等待失败: {final_result['error']}")
        return

    print(f"   ✅ 结果就绪，耗时{elapsed}秒")

    # 检查各平台结果
    results = final_result.get("results", {})
    print(f"   平台结果数: {len(results)}")

    for platform, presult in results.items():
        status = presult.get("status")
        elapsed_time = presult.get('elapsed', 0)
        if status == "done":
            print(f"     {platform}: ✅ 成功 ({elapsed_time}s)")
            content = presult.get("content", "")
            print(f"       内容长度: {len(content)} 字符")
            if content:
                print(f"       内容预览: {content[:100]}...")
        else:
            error = presult.get("error", "unknown")
            print(f"     {platform}: ❌ 失败: {error}")

    print("=== 测试完成 ===")

if __name__ == "__main__":
    main()