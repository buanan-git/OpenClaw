#!/usr/bin/env python3
"""
性能测试 - Web 模式并发搜索（匹配工具实际用法）
每次搜索 = 7 平台并发 + 1 聚合，3 个测试用例顺序执行。
"""
import urllib.request
import urllib.error
import json
import time
import sys

BASE_URL = "http://localhost:8082"
WEB_PLATFORMS = ["DS", "KM", "CD", "DB", "QW", "GPT", "GM"]

# 平台 outer_timeout = plat_timeout + 60
# GM: 480+60=540, 其他默认: 360+60=420, 取最大值+缓冲
WAIT_TIMEOUT = 600  # 覆盖最长平台超时(GM 540s)

PLATFORM_ANOMALY_PATTERNS = {
    "GM": ["CAPTCHA", "输入框定位失败", "定位失败", "页面无法访问", "验证码"],
    "CD": ["region-unavailable", "无内容变化", "30s无内容变化", "未找到结果标记"],
}


def classify_error(platform, error_msg):
    if not error_msg:
        return None
    error_lower = error_msg.lower()
    patterns = PLATFORM_ANOMALY_PATTERNS.get(platform, [])
    for pattern in patterns:
        if pattern.lower() in error_lower:
            return f"{platform}_page_anomaly"
    if "url" in error_lower or "uri" in error_lower:
        return "url_error_page_anomaly"
    return None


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
            return {"error": f"HTTP {e.code}: {e.read().decode('utf-8')}"}
        except:
            return {"error": f"HTTP {e.code}"}
    except Exception as e:
        return {"error": str(e)}


def wait_for_result(search_id, timeout=WAIT_TIMEOUT):
    """等待所有平台完成 + 聚合完成，返回 (platform_results, aggregate)"""
    start = time.time()
    while time.time() - start < timeout:
        result = send_request(f"/api/result?id={search_id}")
        if "error" in result:
            time.sleep(2)
            continue

        all_done = result.get("all_done", False)

        if all_done:
            # 所有平台完成，等待聚合也完成
            agg = send_request(f"/api/aggregate?id={search_id}")
            agg_status = agg.get("status") if "error" not in agg else "pending"

            if agg_status == "done":
                return result.get("results", {}), agg
            elif agg_status == "error":
                return result.get("results", {}), agg
            # 聚合还在运行中，继续等待
            time.sleep(3)
        else:
            time.sleep(3)

    return {"error": f"超时 ({timeout}s)"}, {"status": "timeout"}


def test_one_search(label, prompt):
    """一次搜索: 7平台并发 + 聚合，返回每个平台的耗时和聚合结果"""
    print(f"\n{'='*60}")
    print(f"测试用例: {label}")
    print(f"提示: {prompt[:60]}...")
    print(f"{'='*60}")

    data = {
        "prompt": prompt,
        "platforms": WEB_PLATFORMS,
        "agg_platform": "DS",
        "platform_modes": {"DS": "web", "KM": "web", "CD": "web"},
    }

    request_start = time.time()
    result = send_request("/api/search", data, "POST")
    request_time = time.time() - request_start

    if "error" in result:
        print(f"  搜索请求失败: {result['error']}")
        return None, request_time

    search_id = result.get("search_id")
    if not search_id:
        print(f"  未获取到 search_id")
        return None, request_time

    print(f"  search_id: {search_id}")

    wait_start = time.time()
    platform_results, aggregate = wait_for_result(search_id)
    wait_time = time.time() - wait_start

    total_time = request_time + wait_time

    # 按平台处理结果
    per_platform = {}
    platform_errors = {}

    for p in WEB_PLATFORMS:
        if isinstance(platform_results, dict) and p in platform_results:
            pr = platform_results[p]
            status = pr.get("status", "unknown")
            elapsed = pr.get("elapsed", 0)
            error_msg = pr.get("error", "")
            anomaly = classify_error(p, error_msg)

            success = status == "done"
            if success:
                print(f"  {p}: 成功, 耗时: {elapsed}s")
            elif anomaly:
                print(f"  {p}: 页面异常[{anomaly}]: {str(error_msg)[:60]}")
            else:
                print(f"  {p}: 失败({status}): {str(error_msg)[:60]}")

            per_platform[p] = {
                "success": success,
                "elapsed": elapsed,
                "error": str(error_msg),
                "anomaly_type": anomaly,
            }
        elif isinstance(platform_results, dict) and "error" in platform_results:
            for p in WEB_PLATFORMS:
                per_platform[p] = {
                    "success": False,
                    "elapsed": 0,
                    "error": platform_results.get("error", "请求失败"),
                    "anomaly_type": None,
                }
            platform_errors["_global"] = platform_results.get("error", "")
            print(f"  全局超时/失败: {platform_errors['_global'][:80]}")
            break

    # 聚合结果
    agg_success = aggregate.get("status") == "done" if isinstance(aggregate, dict) else False
    agg_content_len = len(aggregate.get("content", "")) if isinstance(aggregate, dict) else 0
    agg_elapsed = aggregate.get("elapsed", 0) if isinstance(aggregate, dict) else 0

    if agg_success:
        print(f"  聚合: 成功, 耗时: {agg_elapsed}s, 内容长度: {agg_content_len}")
    else:
        agg_error = aggregate.get("error", aggregate.get("status", "未知")) if isinstance(aggregate, dict) else str(aggregate)
        print(f"  聚合: 失败({agg_error})")

    print(f"  总耗时: {total_time:.1f}s")

    return {
        "search_id": search_id,
        "test_case": label,
        "prompt": prompt[:60] + "..." if len(prompt) > 60 else prompt,
        "request_time": request_time,
        "wait_time": wait_time,
        "total_time": total_time,
        "platforms": per_platform,
        "aggregate": {
            "success": agg_success,
            "elapsed": agg_elapsed,
            "content_length": agg_content_len,
            "error": aggregate.get("error", "") if isinstance(aggregate, dict) else str(aggregate),
        },
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
    }, total_time


def main():
    print("=" * 60)
    print("性能测试 - Web 模式（每次搜索 7 平台并发 + 聚合）")
    print("=" * 60)

    test_cases = [
        ("短提示", "简述人工智能的发展历程"),
        ("中等提示", "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字"),
        ("长提示", "全面分析自然语言处理技术的发展历程、关键技术及未来趋势，不少于500字"),
    ]

    all_results = []

    for label, prompt in test_cases:
        search_result, total_time = test_one_search(label, prompt)

        if search_result:
            all_results.append(search_result)
        else:
            all_results.append({
                "test_case": label,
                "prompt": prompt[:60] + "..." if len(prompt) > 60 else prompt,
                "error": "搜索请求失败或无search_id",
                "total_time": total_time,
                "platforms": {},
                "aggregate": {"success": False, "error": "搜索请求失败"},
            })

        # 测试用例间短暂休息，让Chrome资源释放
        time.sleep(10)

    # 汇总报告
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")

    # 扁平化收集每个平台的每个测试用例
    flat_results = []
    for r in all_results:
        for p in WEB_PLATFORMS:
            pp = r.get("platforms", {}).get(p, {})
            flat_results.append({
                "test_case": r["test_case"],
                "platform": p,
                "success": pp.get("success", False),
                "elapsed": pp.get("elapsed", 0),
                "error": pp.get("error", ""),
                "anomaly_type": pp.get("anomaly_type"),
                "timestamp": r.get("timestamp", ""),
            })

    for label, _ in test_cases:
        print(f"\n[{label}]")
        case_results = [r for r in flat_results if r["test_case"] == label]
        for r in case_results:
            if r["success"]:
                print(f"  {r['platform']}: 成功, 耗时: {r['elapsed']}s")
            elif r.get("anomaly_type"):
                print(f"  {r['platform']}: 页面异常[{r['anomaly_type']}]: {r['error'][:40]}")
            else:
                print(f"  {r['platform']}: 失败: {r['error'][:40]}")

        # 该 test case 的聚合
        agg_info = None
        for r in all_results:
            if r["test_case"] == label:
                agg_info = r.get("aggregate", {})
                break
        if agg_info:
            if agg_info.get("success"):
                print(f"  聚合: 成功, {agg_info['content_length']}字符")
            else:
                print(f"  聚合: 失败({agg_info.get('error', '未知')[:40]})")

    successful = [r for r in flat_results if r["success"]]
    anomaly_count = len([r for r in flat_results if r.get("anomaly_type")])
    real_fail = len([r for r in flat_results if not r["success"] and not r.get("anomaly_type")])

    if successful:
        avg_elapsed = sum(r["elapsed"] for r in successful) / len(successful)
        print(f"\n成功项平均 (共{len(successful)}项):")
        print(f"  平台耗时: {avg_elapsed:.1f}s")

    total = len(flat_results)
    anomaly_platforms = sorted(set(r["platform"] for r in flat_results if r.get("anomaly_type")))
    print(f"\n总计: {len(successful)}/{total} 通过 ({len(successful)/total*100:.1f}%)")
    if anomaly_count:
        print(f"页面异常(不计入失败): {anomaly_count}项 -- {', '.join(anomaly_platforms)}")
        real_total = total - anomaly_count
        print(f"排除异常后: {len(successful)}/{real_total} 通过 ({len(successful)/real_total*100:.1f}%)")
    if real_fail:
        print(f"真正失败: {real_fail}项")

    # 聚合统计
    agg_success = [r for r in all_results if r.get("aggregate", {}).get("success")]
    print(f"聚合: {len(agg_success)}/{len(all_results)} 成功")

    # 按平台统计
    platform_stats = {}
    for r in flat_results:
        p = r["platform"]
        if p not in platform_stats:
            platform_stats[p] = {"total": 0, "passed": 0, "anomalies": 0, "times": []}
        platform_stats[p]["total"] += 1
        if r["success"]:
            platform_stats[p]["passed"] += 1
            platform_stats[p]["times"].append(r["elapsed"])
        if r.get("anomaly_type"):
            platform_stats[p]["anomalies"] += 1

    print(f"\n按平台汇总:")
    for p in WEB_PLATFORMS:
        s = platform_stats.get(p, {"total": 0, "passed": 0, "anomalies": 0, "times": []})
        rate = f"{s['passed']/s['total']*100:.0f}%" if s["total"] else "N/A"
        avg_t = f", 平均耗时: {sum(s['times'])/len(s['times']):.1f}s" if s["times"] else ""
        print(f"  {p}: {s['passed']}/{s['total']} ({rate})" + (f" [异常:{s['anomalies']}]" if s["anomalies"] else "") + avg_t)

    # 保存结果
    output_file = "simple_perf_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "mode": "concurrent_7_platforms_per_search",
            "platforms_tested": WEB_PLATFORMS,
            "test_cases": len(test_cases),
            "results": flat_results,
            "search_results": all_results,
            "summary": {
                "total_tests": total,
                "successful_tests": len(successful),
                "success_rate": len(successful) / total * 100 if total else 0,
                "anomaly_count": anomaly_count,
                "real_fail_count": real_fail,
                "aggregation_total": len(all_results),
                "aggregation_success": len(agg_success),
            },
            "platform_stats": {p: {"passed": s["passed"], "total": s["total"],
                                    "avg_elapsed": sum(s["times"])/len(s["times"]) if s["times"] else 0,
                                    "anomalies": s["anomalies"]}
                              for p, s in platform_stats.items()},
        }, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存: {output_file}")
    return len(successful) > 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)