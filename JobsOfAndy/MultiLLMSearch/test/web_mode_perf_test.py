#!/usr/bin/env python3
"""
Web模式性能专项测试
测试所有支持web模式的平台：DS, KIMI, DB, QW, GPT, GM, CD
重点验证DB平台Step4性能（P0修复效果）
"""

import urllib.request
import urllib.error
import json
import time
import sys
from datetime import datetime

BASE_URL = "http://localhost:8082"

# Web模式平台列表（共7个，根据用户指令完整覆盖）
# DS=DeepSeek, DB=豆包, KM=Kimi, QW=千问, GPT=ChatGPT, CD=Claude, GM=Gemini
WEB_MODE_PLATFORMS = ["DS", "DB", "KM", "QW", "GPT", "CD", "GM"]

# 测试用例（简短提示，减少等待时间）
TEST_PROMPTS = [
    "简述人工智能",
    "什么是机器学习",
    "Python是什么",
    "你好",
]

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

def test_platform_quick(platform, prompt, timeout=180):
    """快速测试单个平台"""
    print(f"\n测试平台: {platform}")
    print(f"提示: {prompt[:30]}...")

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
        print(f"  [ERROR] 请求失败: {result['error']}")
        return False, request_time, 0, 0, "request_failed"

    search_id = result.get("search_id")
    if not search_id:
        print(f"  [ERROR] 未获取到search_id")
        return False, request_time, 0, 0, "no_search_id"

    print(f"  [OK] 请求成功, search_id: {search_id}, 请求时间: {request_time:.1f}s")

    # 等待结果（设置超时）
    wait_start = time.time()
    wait_timeout = timeout
    last_status = None

    while time.time() - wait_start < wait_timeout:
        result = send_request(f"/api/result?id={search_id}")
        if "error" in result:
            wait_time = time.time() - wait_start
            print(f"  [ERROR] 查询失败: {result['error']}")
            return False, request_time, wait_time, 0, "query_failed"

        # 检查平台状态
        platform_result = result.get("results", {}).get(platform, {})
        status = platform_result.get("status")
        elapsed = platform_result.get("elapsed", 0)
        error_msg = platform_result.get("error", "")

        # 状态变化时打印
        if status != last_status:
            print(f"    状态: {status}")
            last_status = status

        if status == "done":
            wait_time = time.time() - wait_start
            total_time = request_time + wait_time
            print(f"  [OK] 成功!")
            print(f"     总耗时: {total_time:.1f}s (请求: {request_time:.1f}s, 等待: {wait_time:.1f}s)")
            print(f"     平台报告耗时: {elapsed}s")
            return True, request_time, wait_time, elapsed, "success"
        elif status == "error":
            wait_time = time.time() - wait_start
            print(f"  [ERROR] 平台错误: {error_msg}")
            return False, request_time, wait_time, elapsed, f"platform_error: {error_msg}"

        time.sleep(2)

    # 超时
    wait_time = time.time() - wait_start
    print(f"  [WARNING] 超时 ({wait_timeout}s)")
    return False, request_time, wait_time, 0, "timeout"

def main():
    print("="*60)
    print("Web模式性能专项测试")
    print("="*60)
    print(f"测试平台: {', '.join(WEB_MODE_PLATFORMS)}")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # 7个Web模式平台统一测试（每个平台1个简短提示）
    print(f"\n{'='*60}")
    print("Web模式全平台性能测试（7个平台）")
    print(f"{'='*60}")

    # 平台超时配置（根据历史数据调整）
    PLATFORM_TIMEOUTS = {
        "DS": 120,
        "DB": 180,  # Step4问题历史超时较长
        "KM": 120,
        "QW": 120,
        "GPT": 120,
        "CD": 120,
        "GM": 180,  # 按钮定位问题历史超时较长
    }

    all_results = {}

    for platform in WEB_MODE_PLATFORMS:
        timeout = PLATFORM_TIMEOUTS.get(platform, 120)
        prompt = TEST_PROMPTS[0]  # 所有平台使用相同的简短提示
        print(f"\n--- 测试平台: {platform} (超时: {timeout}s) ---")
        success, req_time, wait_time, elapsed, status = test_platform_quick(platform, prompt, timeout=timeout)
        all_results[platform] = [{
            "prompt": prompt,
            "success": success,
            "total_time": req_time + wait_time,
            "request_time": req_time,
            "wait_time": wait_time,
            "platform_elapsed": elapsed,
            "status": status
        }]
        # 平台间短暂休息，避免浏览器资源冲突
        time.sleep(3)

    # 分析结果
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")

    total_tests = 0
    successful_tests = 0
    platform_stats = {}

    for platform, results in all_results.items():
        if results:
            total = len(results)
            success = sum(1 for r in results if r["success"])
            total_tests += total
            successful_tests += success

            if success > 0:
                avg_time = sum(r["total_time"] for r in results if r["success"]) / success
                platform_stats[platform] = {
                    "success_rate": success/total*100,
                    "avg_time": avg_time,
                    "total_tests": total,
                    "successful_tests": success
                }
                status = f"[OK] {success}/{total} 成功，平均耗时: {avg_time:.1f}s"
            else:
                platform_stats[platform] = {
                    "success_rate": 0,
                    "avg_time": 0,
                    "total_tests": total,
                    "successful_tests": 0
                }
                status = f"[ERROR] 0/{total} 成功"
            print(f"  {platform}: {status}")

    # 7平台性能基准对比分析
    BASELINES = {
        "DS": 45, "DB": 60, "KM": 55, "QW": 40,
        "GPT": 50, "CD": 50, "GM": 52
    }
    print(f"\n{'='*60}")
    print("7平台Web模式性能基准对比")
    print(f"{'='*60}")

    for platform in WEB_MODE_PLATFORMS:
        baseline = BASELINES.get(platform, 50)
        if platform in platform_stats and platform_stats[platform]["successful_tests"] > 0:
            avg = platform_stats[platform]["avg_time"]
            deviation = (avg - baseline) / baseline * 100
            if avg < baseline * 0.9:
                status = f"[OK] {avg:.1f}s (基准{baseline}s, 快{abs(deviation):.0f}%)"
            elif avg < baseline * 1.2:
                status = f"[WARNING] {avg:.1f}s (基准{baseline}s, 慢{deviation:.0f}%)"
            else:
                status = f"[ERROR] {avg:.1f}s (基准{baseline}s, 慢{deviation:.0f}%)"
        elif platform in platform_stats:
            status = "[ERROR] 测试失败"
        else:
            status = "[MISSING] 未测试"
        print(f"  {platform}: {status}")

    # 平台覆盖完整性检查
    tested = set(all_results.keys())
    expected = set(WEB_MODE_PLATFORMS)
    missing = expected - tested
    if missing:
        print(f"\n[WARNING] 平台覆盖不完整，缺少: {', '.join(missing)}")
    else:
        print(f"\n[OK] 7个Web模式平台全部覆盖")

    # 保存结果
    output_file = "web_mode_perf_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": datetime.now().isoformat(),
            "test_strategy": "web_mode_only",
            "platforms_tested": list(all_results.keys()),
            "results": all_results,
            "platform_stats": platform_stats,
            "summary": {
                "total_tests": total_tests,
                "successful_tests": successful_tests,
                "success_rate": successful_tests/total_tests*100 if total_tests > 0 else 0
            }
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存: {output_file}")

    # 返回整体成功状态（至少有一个平台成功）
    return successful_tests > 0

if __name__ == "__main__":
    # 先检查服务是否运行
    try:
        resp = urllib.request.urlopen(f"{BASE_URL}/", timeout=5)
        print("[OK] MultiLLMSearch服务运行正常")
    except Exception as e:
        print(f"[ERROR] MultiLLMSearch服务不可用: {e}")
        print("请先启动MultiLLMSearch.exe")
        sys.exit(1)

    success = main()
    sys.exit(0 if success else 1)