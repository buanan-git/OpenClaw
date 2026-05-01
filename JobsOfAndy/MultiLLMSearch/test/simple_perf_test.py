#!/usr/bin/env python3
"""
简单性能测试 - 测试单个平台（DB）的响应时间
"""

import urllib.request
import urllib.error
import json
import time
import sys

BASE_URL = "http://localhost:8082"

def send_request(endpoint, data=None, method="GET"):
    """发送HTTP请求"""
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

def wait_for_result(search_id, timeout=180):
    """等待搜索结果"""
    start = time.time()
    while time.time() - start < timeout:
        result = send_request(f"/api/result?id={search_id}")
        if "error" in result:
            return result

        # 检查是否所有平台都已完成
        all_done = True
        any_error = False

        for platform, presult in result.get("results", {}).items():
            status = presult.get("status")
            if status not in ["done", "error"]:
                all_done = False
            elif status == "error":
                any_error = True

        if all_done:
            return result

        time.sleep(2)

    return {"error": f"超时 ({timeout}s)"}

def test_platform(platform, prompt):
    """测试单个平台"""
    print(f"\n测试平台: {platform}")
    print(f"提示: {prompt[:50]}...")

    # 发送搜索请求
    data = {
        "prompt": prompt,
        "platforms": [platform],
        "agg_platform": "BO"
    }

    request_start = time.time()
    result = send_request("/api/search", data, "POST")
    request_time = time.time() - request_start

    if "error" in result:
        print(f"  请求失败: {result['error']}")
        return False, 0, 0, 0

    search_id = result.get("search_id")
    if not search_id:
        print("  未获取到search_id")
        return False, 0, 0, 0

    print(f"  请求成功, search_id: {search_id}, 请求时间: {request_time:.1f}s")

    # 等待结果
    wait_start = time.time()
    final_result = wait_for_result(search_id, timeout=120)
    wait_time = time.time() - wait_start

    if "error" in final_result:
        print(f"  等待结果失败: {final_result['error']}")
        return False, request_time, wait_time, 0

    # 分析结果
    total_time = request_time + wait_time
    platform_result = final_result.get("results", {}).get(platform, {})
    status = platform_result.get("status")
    elapsed = platform_result.get("elapsed", 0)
    error_msg = platform_result.get("error", "")

    if status == "done":
        print(f"  ✅ 成功, 总耗时: {total_time:.1f}s (请求: {request_time:.1f}s, 等待: {wait_time:.1f}s)")
        print(f"     平台报告耗时: {elapsed}s")
        if error_msg:
            print(f"     警告: {error_msg}")
        return True, request_time, wait_time, elapsed
    else:
        print(f"  ❌ 失败: {error_msg}")
        return False, request_time, wait_time, elapsed

def main():
    print("="*60)
    print("简单性能测试 - Web模式平台")
    print("="*60)

    # 测试用例
    test_cases = [
        ("DB", "简述人工智能的发展历程"),
        ("DB", "请详细说明机器学习的主要算法类型、应用场景和优缺点"),
        ("KM", "请详细分析云计算的主要服务模式（IaaS、PaaS、SaaS）及其典型应用场景"),
        ("GM", "全面分析自然语言处理技术的发展历程、关键技术及未来趋势"),
    ]

    results = []

    for platform, prompt in test_cases:
        success, req_time, wait_time, elapsed = test_platform(platform, prompt)
        results.append({
            "platform": platform,
            "prompt": prompt[:50] + "..." if len(prompt) > 50 else prompt,
            "success": success,
            "request_time": req_time,
            "wait_time": wait_time,
            "platform_elapsed": elapsed,
            "total_time": req_time + wait_time,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        })

        # 短暂休息
        time.sleep(3)

    # 汇总结果
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")

    for res in results:
        status = "✅ 通过" if res["success"] else "❌ 失败"
        print(f"  {res['platform']}: {status}, 总耗时: {res['total_time']:.1f}s (请求: {res['request_time']:.1f}s, 等待: {res['wait_time']:.1f}s)")

    # 计算平均耗时
    successful = [r for r in results if r["success"]]
    if successful:
        avg_total = sum(r["total_time"] for r in successful) / len(successful)
        avg_request = sum(r["request_time"] for r in successful) / len(successful)
        avg_wait = sum(r["wait_time"] for r in successful) / len(successful)

        print(f"\n成功测试平均耗时:")
        print(f"  总耗时: {avg_total:.1f}s")
        print(f"  请求时间: {avg_request:.1f}s")
        print(f"  等待时间: {avg_wait:.1f}s")

    # 保存结果到文件
    output_file = "simple_perf_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": results,
            "summary": {
                "total_tests": len(results),
                "successful_tests": len(successful),
                "success_rate": len(successful) / len(results) * 100 if results else 0
            }
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存: {output_file}")

    # 返回成功状态
    return len(successful) > 0

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)