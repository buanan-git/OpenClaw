#!/usr/bin/env python3
"""
快速性能测试脚本
测试DB、KM、GM三个web平台，重点关注DB平台Step4性能
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from test.test_runner import PerformanceTestRunner
import time
import json

def main():
    print("="*60)
    print("Web模式性能快速测试 (DB/KM/GM)")
    print("="*60)

    # 创建测试运行器
    runner = PerformanceTestRunner()

    # 定义要测试的平台和测试用例
    test_cases = [
        # (测试ID, 提示词, 平台列表, 类别)
        ("DB-P01", "简述人工智能的发展历程", ["DB"], "short_response"),
        ("DB-P02", "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字", ["DB"], "medium_response"),
        ("KM-P01", "请详细分析云计算的主要服务模式（IaaS、PaaS、SaaS）及其典型应用场景，不少于400字", ["KM"], "medium_response"),
        ("GM-P01", "全面分析自然语言处理技术的发展历程、关键技术（如Transformer、BERT、GPT等）及未来趋势，不少于600字", ["GM"], "long_response"),
    ]

    results = []

    for test_id, prompt, platforms, category in test_cases:
        print(f"\n[{test_id}] 开始测试: {prompt[:50]}...")
        print(f"  平台: {platforms}, 类别: {category}")

        start_time = time.time()
        success = runner.run_performance_test(test_id, prompt, platforms, category)
        elapsed = time.time() - start_time

        results.append({
            "test_id": test_id,
            "platforms": platforms,
            "success": success,
            "elapsed": elapsed,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        })

        # 短暂休息，避免请求过载
        time.sleep(5)

    # 分析结果
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print(f"{'='*60}")

    for res in results:
        status = "[PASS] 通过" if res["success"] else "[FAIL] 失败"
        print(f"  {res['test_id']}: {status}, 耗时: {res['elapsed']:.1f}s, 平台: {res['platforms']}")

    # 平台性能统计
    print(f"\n平台性能统计:")
    runner.analyze_performance()

    # 生成报告
    report_file = "quick_performance_report.json"
    runner.generate_performance_report(report_file)

    # 提供优化建议
    runner.print_performance_recommendations()

    print(f"\n测试完成，详细报告: {report_file}")

    # 将关键结果写入windows_status.json的共享数据
    # 这里可以添加代码更新状态文件

    return all(r["success"] for r in results)

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)