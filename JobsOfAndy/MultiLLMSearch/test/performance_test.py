#!/usr/bin/env python3
"""
MultiLLMSearch 性能优化测试脚本
专注于全链路耗时优化：prompt提交→等待响应→定位复制按钮→复制粘贴

测试重点：
- P系列：性能专项测试（响应长度、类型、复杂度）
- B系列：边界性能测试（超长输入、特殊字符）
- C系列：浏览器场景性能（实例复用、多标签）
- M系列：多平台并发性能

性能测量维度：
1. 全链路总耗时（端到端）
2. 各阶段耗时（step1-step5如可用）
3. 平台性能对比
4. 性能退化检测
"""

import urllib.request
import urllib.error
import json
import time
import os
import statistics
from datetime import datetime
from typing import Dict, List, Any, Optional

BASE_URL = "http://localhost:8082"

class PerformanceTestRunner:
    """性能优化测试运行器"""

    def __init__(self):
        self.results = []
        self.performance_data = []  # 详细性能数据
        self.platform_stats = {}    # 平台性能统计

        # 性能基准（来自现有test_runner.py）
        self.performance_baseline = {
            "DS": {"total_time": 45, "step1": 1, "step2": 0.5, "step3": 30, "step4": 2, "step5": 5},
            "DB": {"total_time": 60, "step1": 1, "step2": 0.5, "step3": 40, "step4": 3, "step5": 7},
            "KM": {"total_time": 55, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 7},
            "QW": {"total_time": 40, "step1": 1, "step2": 0.5, "step3": 25, "step4": 2, "step5": 5}
        }

        # 阶段定义说明
        self.stage_definitions = {
            "step1": "Prompt提交（请求发送→LLM平台接收）",
            "step2": "等待响应（LLM接收→开始生成响应）",
            "step3": "响应生成（开始生成→响应稳定可复制）",
            "step4": "定位复制（响应稳定→复制按钮点击）",
            "step5": "复制输出（点击复制→内容粘贴到输出）"
        }

        # 测试用例库
        self.test_cases = {
            # P系列：性能专项测试
            "P01": {"prompt": "简述人工智能的发展历程", "platforms": ["QW"], "category": "short_response"},
            "P02": {"prompt": "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字", "platforms": ["DS"], "category": "medium_response"},
            "P03": {"prompt": "全面分析深度学习在计算机视觉领域的应用，包括卷积神经网络、目标检测、图像分割等关键技术，并讨论未来发展趋势，不少于500字", "platforms": ["DB"], "category": "long_response"},
            "P04": {"prompt": "用Python实现一个快速排序算法，要求包含详细注释和测试用例", "platforms": ["QW"], "category": "code_response"},
            "P05": {"prompt": "用表格形式列出常见的数据库类型、特点、适用场景和优缺点", "platforms": ["DB"], "category": "table_response"},

            # B系列：边界性能测试
            "B10": {"prompt": "测试" * 100, "platforms": ["QW"], "category": "long_prompt"},  # 300字符
            "B11": {"prompt": "特殊字符测试：\n换行\t制表符\\转义符`代码`**加粗**", "platforms": ["QW"], "category": "special_chars"},
            "B12": {"prompt": "Mixed language test: 中文English混合测试 avec français", "platforms": ["QW"], "category": "mixed_language"},

            # M系列：多平台并发
            "M01": {"prompt": "什么是云计算？", "platforms": ["DS", "QW"], "category": "dual_platform"},
            "M02": {"prompt": "解释区块链技术原理", "platforms": ["DS", "DB", "QW"], "category": "triple_platform"},
        }

    def send_request(self, endpoint, data=None, method="GET"):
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

    def wait_for_result(self, search_id, timeout=180):
        """等待搜索完成"""
        start = time.time()
        while time.time() - start < timeout:
            result = self.send_request(f"/api/result?id={search_id}")
            if result.get("all_done"):
                return result
            time.sleep(2)
        return {"error": "Timeout"}

    def run_performance_test(self, test_id, prompt, platforms, category=""):
        """执行性能测试并记录详细数据"""
        print(f"\n[{test_id}] 性能测试: {prompt[:50]}...")
        print(f"  平台: {platforms}, 类别: {category}")

        # 记录开始时间
        test_start = time.time()

        # 发送搜索请求
        data = {
            "prompt": prompt,
            "platforms": platforms,
            "agg_platform": "BO"
        }

        request_start = time.time()
        result = self.send_request("/api/search", data, "POST")
        request_time = time.time() - request_start

        if "error" in result:
            self.record_result(test_id, "FAIL", 0, f"请求失败: {result['error']}")
            return False

        search_id = result.get("search_id")
        if not search_id:
            self.record_result(test_id, "FAIL", 0, "未获取到search_id")
            return False

        # 等待结果
        wait_start = time.time()
        final_result = self.wait_for_result(search_id)
        wait_time = time.time() - wait_start

        if "error" in final_result:
            self.record_result(test_id, "FAIL", wait_time, f"等待失败: {final_result['error']}")
            return False

        # 分析各平台结果
        total_elapsed = time.time() - test_start
        platform_details = []
        all_pass = True

        for platform, presult in final_result.get("results", {}).items():
            status = presult.get("status")
            platform_elapsed = presult.get('elapsed', 0)

            if status == "done":
                platform_details.append(f"{platform}:{platform_elapsed}s")
                # 记录平台性能数据
                self._record_platform_performance(platform, platform_elapsed, len(prompt))
            else:
                platform_details.append(f"{platform}:FAIL({presult.get('error', 'unknown')})")
                all_pass = False

        # 记录结果
        status = "PASS" if all_pass else "FAIL"
        detail = f"总耗时:{total_elapsed:.1f}s, 请求:{request_time:.1f}s, 等待:{wait_time:.1f}s, 平台:{','.join(platform_details)}"

        self.results.append({
            "id": test_id,
            "status": status,
            "total_elapsed": total_elapsed,
            "request_time": request_time,
            "wait_time": wait_time,
            "prompt_length": len(prompt),
            "platforms": platforms,
            "category": category,
            "detail": detail,
            "timestamp": datetime.now().isoformat()
        })

        # 记录详细性能数据
        perf_data = {
            "test_id": test_id,
            "timestamp": datetime.now().isoformat(),
            "total_elapsed": total_elapsed,
            "request_time": request_time,
            "wait_time": wait_time,
            "prompt_length": len(prompt),
            "platforms": platforms,
            "platform_results": final_result.get("results", {})
        }
        self.performance_data.append(perf_data)

        print(f"  [{status}] {detail}")
        return all_pass

    def _record_platform_performance(self, platform, elapsed, prompt_length):
        """记录平台性能数据"""
        if platform not in self.platform_stats:
            self.platform_stats[platform] = {
                "count": 0,
                "total_time": 0,
                "times": [],
                "prompt_lengths": []
            }

        stats = self.platform_stats[platform]
        stats["count"] += 1
        stats["total_time"] += elapsed
        stats["times"].append(elapsed)
        stats["prompt_lengths"].append(prompt_length)

    def run_test_suite(self, suite_name, test_ids):
        """运行测试套件"""
        print(f"\n{'='*60}")
        print(f"运行测试套件: {suite_name}")
        print(f"{'='*60}")

        for test_id in test_ids:
            if test_id in self.test_cases:
                test_case = self.test_cases[test_id]
                self.run_performance_test(
                    test_id,
                    test_case["prompt"],
                    test_case["platforms"],
                    test_case["category"]
                )
            else:
                print(f"  警告: 测试用例 {test_id} 未定义")

    def analyze_performance(self):
        """分析性能数据"""
        print(f"\n{'='*60}")
        print("性能分析报告")
        print(f"{'='*60}")

        if not self.results:
            print("  无性能数据可分析")
            return

        # 总体统计
        total_tests = len(self.results)
        passed_tests = sum(1 for r in self.results if r["status"] == "PASS")
        pass_rate = (passed_tests / total_tests * 100) if total_tests > 0 else 0

        total_times = [r["total_elapsed"] for r in self.results]
        avg_total_time = statistics.mean(total_times) if total_times else 0
        max_total_time = max(total_times) if total_times else 0
        min_total_time = min(total_times) if total_times else 0

        print(f"测试总数: {total_tests}")
        print(f"通过率: {pass_rate:.1f}% ({passed_tests}/{total_tests})")
        print(f"总耗时统计: 平均{avg_total_time:.1f}s, 最小{min_total_time:.1f}s, 最大{max_total_time:.1f}s")

        # 平台性能对比
        print(f"\n平台性能对比:")
        print("-"*40)
        for platform, stats in self.platform_stats.items():
            if stats["times"]:
                avg_time = statistics.mean(stats["times"])
                median_time = statistics.median(stats["times"])
                count = stats["count"]

                # 与基准对比
                baseline = self.performance_baseline.get(platform, {}).get("total_time", 0)
                deviation = ((avg_time - baseline) / baseline * 100) if baseline > 0 else 0

                print(f"  {platform}: {count}次, 平均{avg_time:.1f}s, 中位数{median_time:.1f}s")
                print(f"    基准: {baseline}s, 偏差: {deviation:+.1f}%")

        # 按类别分析
        print(f"\n按响应类别分析:")
        print("-"*40)
        categories = {}
        for r in self.results:
            cat = r.get("category", "unknown")
            if cat not in categories:
                categories[cat] = {"count": 0, "times": []}
            categories[cat]["count"] += 1
            categories[cat]["times"].append(r["total_elapsed"])

        for cat, data in categories.items():
            if data["times"]:
                avg_time = statistics.mean(data["times"])
                print(f"  {cat}: {data['count']}次, 平均{avg_time:.1f}s")

        # 识别性能瓶颈
        print(f"\n性能瓶颈识别:")
        print("-"*40)
        if total_times:
            slow_threshold = statistics.mean(total_times) * 1.5  # 比平均慢50%
            slow_tests = [r for r in self.results if r["total_elapsed"] > slow_threshold]

            if slow_tests:
                print(f"  发现{len(slow_tests)}个较慢测试（>{slow_threshold:.1f}s）:")
                for r in slow_tests[:3]:  # 显示前3个
                    print(f"    {r['id']}: {r['total_elapsed']:.1f}s, {r['detail'][:50]}")
            else:
                print("  未发现显著性能瓶颈")

    def generate_performance_report(self, output_file="performance_report.json"):
        """生成详细性能报告"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_tests": len(self.results),
                "passed_tests": sum(1 for r in self.results if r["status"] == "PASS"),
                "total_elapsed_avg": statistics.mean([r["total_elapsed"] for r in self.results]) if self.results else 0,
                "total_elapsed_min": min([r["total_elapsed"] for r in self.results]) if self.results else 0,
                "total_elapsed_max": max([r["total_elapsed"] for r in self.results]) if self.results else 0,
            },
            "platform_stats": self.platform_stats,
            "category_stats": {},
            "detailed_results": self.results,
            "performance_data": self.performance_data,
            "baseline_comparison": {}
        }

        # 计算类别统计
        categories = {}
        for r in self.results:
            cat = r.get("category", "unknown")
            if cat not in categories:
                categories[cat] = {"count": 0, "total_elapsed": 0, "times": []}
            categories[cat]["count"] += 1
            categories[cat]["total_elapsed"] += r["total_elapsed"]
            categories[cat]["times"].append(r["total_elapsed"])

        for cat, data in categories.items():
            if data["times"]:
                categories[cat]["avg_elapsed"] = statistics.mean(data["times"])
                categories[cat]["median_elapsed"] = statistics.median(data["times"])

        report["category_stats"] = categories

        # 基准对比
        for platform, stats in self.platform_stats.items():
            if stats["times"]:
                avg_time = statistics.mean(stats["times"])
                baseline = self.performance_baseline.get(platform, {}).get("total_time", 0)
                report["baseline_comparison"][platform] = {
                    "actual_avg": avg_time,
                    "baseline": baseline,
                    "deviation_percent": ((avg_time - baseline) / baseline * 100) if baseline > 0 else 0,
                    "samples": len(stats["times"])
                }

        # 保存报告
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            print(f"\n详细性能报告已保存: {output_file}")
            return output_file
        except Exception as e:
            print(f"保存报告失败: {e}")
            return None

    def print_recommendations(self):
        """基于性能数据生成优化建议"""
        print(f"\n{'='*60}")
        print("性能优化建议")
        print(f"{'='*60}")

        if not self.platform_stats:
            print("  无足够数据生成建议")
            return

        recommendations = []

        # 分析各平台性能
        for platform, stats in self.platform_stats.items():
            if stats["times"]:
                avg_time = statistics.mean(stats["times"])
                baseline = self.performance_baseline.get(platform, {}).get("total_time", 0)

                if baseline > 0 and avg_time > baseline * 1.2:  # 比基准慢20%以上
                    recommendations.append({
                        "priority": "high",
                        "platform": platform,
                        "issue": f"{platform}平台平均耗时{avg_time:.1f}s，比基准{baseline}s慢{((avg_time-baseline)/baseline*100):.1f}%",
                        "suggestion": f"优化{platform}平台的全链路性能，检查网络连接、API调用或浏览器自动化效率"
                    })
                elif avg_time > 60:  # 超过60秒
                    recommendations.append({
                        "priority": "high",
                        "platform": platform,
                        "issue": f"{platform}平台平均耗时{avg_time:.1f}s，超过60秒阈值",
                        "suggestion": "检查超时设置，优化响应等待策略，考虑增加并发或缓存"
                    })

        # 按优先级排序
        recommendations.sort(key=lambda x: 0 if x["priority"] == "high" else 1)

        if recommendations:
            print("  建议优化点:")
            for i, rec in enumerate(recommendations[:5], 1):  # 最多5个
                print(f"  {i}. [{rec['priority'].upper()}] {rec['issue']}")
                print(f"     建议: {rec['suggestion']}")
        else:
            print("  性能表现符合预期，暂无紧急优化需求")

        # 通用建议
        print(f"\n  通用优化建议:")
        print("    1. 启用细粒度性能日志（step1-step5阶段耗时）")
        print("    2. 监控浏览器实例复用率和内存使用")
        print("    3. 实现响应内容长度与耗时关联分析")
        print("    4. 建立持续性能监控和告警机制")


def main():
    """主函数"""
    print("MultiLLMSearch 性能优化测试")
    print("="*60)

    runner = PerformanceTestRunner()

    # 运行性能测试套件
    suites = {
        "基础性能测试": ["P01", "P02", "P03"],
        "内容类型性能": ["P04", "P05"],
        "边界性能测试": ["B10", "B11", "B12"],
        "多平台并发": ["M01", "M02"]
    }

    for suite_name, test_ids in suites.items():
        runner.run_test_suite(suite_name, test_ids)

    # 分析性能
    runner.analyze_performance()

    # 生成报告
    report_file = runner.generate_performance_report()

    # 提供优化建议
    runner.print_recommendations()

    print(f"\n{'='*60}")
    print("测试完成")
    print(f"{'='*60}")

    if report_file:
        print(f"请将性能报告提供给WSL实例分析: {report_file}")
        print(f"WSL实例可运行: python .claude/sync/log_analyzer.py --log 相关日志文件")


if __name__ == "__main__":
    main()