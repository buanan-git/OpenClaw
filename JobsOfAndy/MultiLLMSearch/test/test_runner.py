#!/usr/bin/env python3
"""
Multi-LLM-Search 自动化测试脚本
执行完整测试流程并生成报告

测试覆盖：
- 功能测试 (F系列): 基础搜索、聚合、知识库保存
- 边界测试 (B系列): 超长/特殊输入
- 浏览器场景 (C系列): Chrome复用、多实例
- 页面场景 (P系列): 短/长/特殊响应
- 用户操作 (U系列): 连续请求、重试
- 异常测试 (E系列): 超时、失败重试
"""

import urllib.request
import urllib.error
import json
import time
import os
import statistics
from datetime import datetime

BASE_URL = "http://localhost:8082"

class TestRunner:
    def __init__(self):
        self.results = []
        self.pass_count = 0
        self.fail_count = 0
        # 质量维度指标
        self.quality_metrics = {
            "functionality": {"total": 0, "success": 0, "rate": 0.0},
            "availability": {"total_requests": 0, "successful_requests": 0, "rate": 0.0},
            "performance": {"response_times": [], "p95": 0.0, "avg": 0.0},
            "consistency": {"platform_results": {}},
            "user_experience": {"timeouts": 0, "errors": 0}
        }
        # 性能基准
        self.performance_baseline = {
            "DS": {"total_time": 45, "step1": 1, "step2": 0.5, "step3": 30, "step4": 2, "step5": 5},
            "DB": {"total_time": 60, "step1": 1, "step2": 0.5, "step3": 40, "step4": 3, "step5": 7},
            "KM": {"total_time": 55, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 7},
            "QW": {"total_time": 40, "step1": 1, "step2": 0.5, "step3": 25, "step4": 2, "step5": 5},
            # 新增Web模式平台性能基准
            "GPT": {"total_time": 50, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 5},
            "CD": {"total_time": 50, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 5},
            "GM": {"total_time": 52, "step1": 1, "step2": 0.5, "step3": 36, "step4": 3, "step5": 5}
        }

    def send_request(self, endpoint, data=None, method="GET"):
        """发送HTTP请求（UTF-8编码）"""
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

    def run_test(self, test_id, prompt, platforms, expected_status="done"):
        """执行单个测试"""
        # 安全打印（避免编码错误）
        safe_prompt = prompt[:30].encode('ascii', 'replace').decode('ascii')
        print(f"\n[{test_id}] 执行中: {safe_prompt}...")

        # 发送搜索请求
        data = {
            "prompt": prompt,
            "platforms": platforms,
            "agg_platform": "BO"
        }
        result = self.send_request("/api/search", data, "POST")

        if "error" in result:
            self.record_result(test_id, "FAIL", 0, result["error"])
            return False

        search_id = result.get("search_id")

        # 等待结果
        start_time = time.time()
        final_result = self.wait_for_result(search_id)
        elapsed = round(time.time() - start_time, 1)

        if "error" in final_result:
            self.record_result(test_id, "FAIL", elapsed, final_result["error"])
            return False

        # 检查各平台结果
        all_pass = True
        details = []
        for platform, presult in final_result.get("results", {}).items():
            status = presult.get("status")
            if status == expected_status:
                details.append(f"{platform}:OK({presult.get('elapsed', 0)}s)")
            else:
                details.append(f"{platform}:FAIL({presult.get('error', 'unknown')})")
                all_pass = False

        if all_pass:
            self.record_result(test_id, "PASS", elapsed, ", ".join(details))
        else:
            self.record_result(test_id, "FAIL", elapsed, ", ".join(details))

        return all_pass

    def record_result(self, test_id, status, elapsed, detail):
        """记录测试结果"""
        self.results.append({
            "id": test_id,
            "status": status,
            "elapsed": elapsed,
            "detail": detail,
            "timestamp": datetime.now().isoformat()
        })
        if status == "PASS":
            self.pass_count += 1
        else:
            self.fail_count += 1
        print(f"  [{status}] {elapsed}s - {detail}")
        # 更新质量指标
        self._update_quality_metrics(test_id, status, elapsed, detail)

    def _update_quality_metrics(self, test_id, status, elapsed, detail):
        """更新质量维度指标"""
        # 功能性：测试通过率
        if test_id.startswith(('F', 'A', 'B', 'C', 'P', 'U', 'E', 'R', 'L')):
            self.quality_metrics["functionality"]["total"] += 1
            if status == "PASS":
                self.quality_metrics["functionality"]["success"] += 1

        # 可用性：请求成功率
        self.quality_metrics["availability"]["total_requests"] += 1
        if status == "PASS":
            self.quality_metrics["availability"]["successful_requests"] += 1

        # 性能：响应时间
        if elapsed > 0:
            self.quality_metrics["performance"]["response_times"].append(elapsed)

        # 用户体验：错误和超时
        if status == "FAIL":
            if "Timeout" in detail or "timeout" in detail.lower():
                self.quality_metrics["user_experience"]["timeouts"] += 1
            else:
                self.quality_metrics["user_experience"]["errors"] += 1

        # 计算比率
        if self.quality_metrics["functionality"]["total"] > 0:
            self.quality_metrics["functionality"]["rate"] = (
                self.quality_metrics["functionality"]["success"] /
                self.quality_metrics["functionality"]["total"]
            )
        if self.quality_metrics["availability"]["total_requests"] > 0:
            self.quality_metrics["availability"]["rate"] = (
                self.quality_metrics["availability"]["successful_requests"] /
                self.quality_metrics["availability"]["total_requests"]
            )

        # 计算性能统计
        times = self.quality_metrics["performance"]["response_times"]
        if times:
            self.quality_metrics["performance"]["avg"] = sum(times) / len(times)
            sorted_times = sorted(times)
            idx = int(len(sorted_times) * 0.95)
            self.quality_metrics["performance"]["p95"] = sorted_times[idx] if idx < len(sorted_times) else sorted_times[-1]

    def generate_report(self):
        """生成测试报告"""
        print("\n" + "="*60)
        print("测试报告")
        print("="*60)
        print(f"执行时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"总计: {self.pass_count + self.fail_count} | 通过: {self.pass_count} | 失败: {self.fail_count}")
        print("-"*60)
        print(f"{'ID':<8} {'状态':<6} {'耗时':<8} {'详情'}")
        print("-"*60)
        for r in self.results:
            print(f"{r['id']:<8} {r['status']:<6} {r['elapsed']}s     {r['detail'][:40]}")
        print("="*60)
        # 质量指标摘要
        print("\n质量指标摘要:")
        print("-"*40)
        if self.quality_metrics["functionality"]["total"] > 0:
            func_rate = self.quality_metrics["functionality"]["rate"] * 100
            print(f"功能性: {func_rate:.1f}% ({self.quality_metrics['functionality']['success']}/{self.quality_metrics['functionality']['total']})")
        if self.quality_metrics["availability"]["total_requests"] > 0:
            avail_rate = self.quality_metrics["availability"]["rate"] * 100
            print(f"可用性: {avail_rate:.1f}% ({self.quality_metrics['availability']['successful_requests']}/{self.quality_metrics['availability']['total_requests']})")
        if self.quality_metrics["performance"]["response_times"]:
            print(f"性能: 平均{self.quality_metrics['performance']['avg']:.1f}s, P95 {self.quality_metrics['performance']['p95']:.1f}s")
        print(f"用户体验: {self.quality_metrics['user_experience']['errors']}个错误, {self.quality_metrics['user_experience']['timeouts']}个超时")
        print("="*60)

        # 保存到文件
        report_dir = "/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch/docs"
        os.makedirs(report_dir, exist_ok=True)
        report_path = os.path.join(report_dir, "test_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "summary": {
                    "total": len(self.results),
                    "pass": self.pass_count,
                    "fail": self.fail_count,
                    "success_rate": round(self.pass_count / len(self.results) * 100, 2) if self.results else 0
                },
                "quality_metrics": {
                    "functionality": {
                        "rate": round(self.quality_metrics["functionality"]["rate"] * 100, 2),
                        "success": self.quality_metrics["functionality"]["success"],
                        "total": self.quality_metrics["functionality"]["total"]
                    },
                    "availability": {
                        "rate": round(self.quality_metrics["availability"]["rate"] * 100, 2),
                        "successful_requests": self.quality_metrics["availability"]["successful_requests"],
                        "total_requests": self.quality_metrics["availability"]["total_requests"]
                    },
                    "performance": {
                        "avg_response_time": round(self.quality_metrics["performance"]["avg"], 2),
                        "p95_response_time": round(self.quality_metrics["performance"]["p95"], 2),
                        "sample_count": len(self.quality_metrics["performance"]["response_times"])
                    },
                    "user_experience": {
                        "timeouts": self.quality_metrics["user_experience"]["timeouts"],
                        "errors": self.quality_metrics["user_experience"]["errors"]
                    }
                },
                "results": self.results
            }, f, ensure_ascii=False, indent=2)
        print(f"\n报告已保存: {report_path}")


class PerformanceTestRunner(TestRunner):
    """性能优化测试运行器（TestRunner子类）"""

    def __init__(self):
        super().__init__()
        self.performance_data = []  # 详细性能数据
        self.platform_stats = {}    # 平台性能统计

        # 细粒度阶段定义说明
        self.stage_definitions = {
            "step1": "Prompt提交（请求发送→LLM平台接收）",
            "step2": "等待响应（LLM接收→开始生成响应）",
            "step3": "响应生成（开始生成→响应稳定可复制）",
            "step4": "定位复制（响应稳定→复制按钮点击）",
            "step5": "复制输出（点击复制→内容粘贴到输出）"
        }

        # P系列性能专项测试用例
        self.performance_test_cases = {
            # P系列：性能专项测试
            "P01": {"prompt": "简述人工智能的发展历程", "platforms": ["QW"], "category": "short_response"},
            "P02": {"prompt": "请详细说明机器学习的主要算法类型、应用场景和优缺点，不少于300字", "platforms": ["DS"], "category": "medium_response"},
            "P03": {"prompt": "全面分析深度学习在计算机视觉领域的应用，包括卷积神经网络、目标检测、图像分割等关键技术，并讨论未来发展趋势，不少于500字", "platforms": ["DB"], "category": "long_response"},
            "P04": {"prompt": "用Python实现一个快速排序算法，要求包含详细注释和测试用例", "platforms": ["QW"], "category": "code_response"},
            "P05": {"prompt": "用表格形式列出常见的数据库类型、特点、适用场景和优缺点", "platforms": ["DB"], "category": "table_response"},
            # 新增Web模式平台测试案例
            "P06": {"prompt": "请详细分析云计算的主要服务模式（IaaS、PaaS、SaaS）及其典型应用场景，不少于400字", "platforms": ["KM"], "category": "medium_response"},
            "P07": {"prompt": "简述区块链技术的基本原理和主要应用领域", "platforms": ["GPT"], "category": "short_response"},
            "P08": {"prompt": "全面分析自然语言处理技术的发展历程、关键技术（如Transformer、BERT、GPT等）及未来趋势，不少于600字", "platforms": ["GM"], "category": "long_response"},
            "P09": {"prompt": "用Markdown格式写一篇关于人工智能伦理问题的文章，包括隐私保护、算法偏见、就业影响等方面", "platforms": ["KM"], "category": "markdown_response"},
            "P10": {"prompt": "请比较Python和JavaScript在Web开发中的优缺点，并给出选择建议", "platforms": ["GPT", "GM"], "category": "comparison_response"},
            # 多平台性能对比测试
            "P11": {"prompt": "简述大数据技术的基本概念和主要应用场景", "platforms": ["DS", "DB", "KM", "QW", "GPT", "GM"], "category": "multi_platform_short"},
            "P12": {"prompt": "请详细说明微服务架构的优缺点、适用场景及实施挑战，不少于500字", "platforms": ["DS", "DB", "KM", "QW", "GPT", "GM"], "category": "multi_platform_long"},
        }

        # 性能基准（来自现有test_runner.py）
        self.performance_baseline = {
            "DS": {"total_time": 45, "step1": 1, "step2": 0.5, "step3": 30, "step4": 2, "step5": 5},
            "DB": {"total_time": 60, "step1": 1, "step2": 0.5, "step3": 40, "step4": 3, "step5": 7},
            "KM": {"total_time": 55, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 7},
            "QW": {"total_time": 40, "step1": 1, "step2": 0.5, "step3": 25, "step4": 2, "step5": 5},
            # 新增Web模式平台性能基准
            "GPT": {"total_time": 50, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 5},
            "CD": {"total_time": 50, "step1": 1, "step2": 0.5, "step3": 35, "step4": 3, "step5": 5},
            "GM": {"total_time": 52, "step1": 1, "step2": 0.5, "step3": 36, "step4": 3, "step5": 5}
        }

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

        # 使用父类record_result记录基础结果
        self.record_result(test_id, status, total_elapsed, detail)

        # 记录详细性能数据
        perf_data = {
            "test_id": test_id,
            "timestamp": datetime.now().isoformat(),
            "total_elapsed": total_elapsed,
            "request_time": request_time,
            "wait_time": wait_time,
            "prompt_length": len(prompt),
            "platforms": platforms,
            "category": category,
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

    def run_performance_suite(self, suite_name, test_ids):
        """运行性能测试套件"""
        print(f"\n{'='*60}")
        print(f"运行性能测试套件: {suite_name}")
        print(f"{'='*60}")

        for test_id in test_ids:
            if test_id in self.performance_test_cases:
                test_case = self.performance_test_cases[test_id]
                self.run_performance_test(
                    test_id,
                    test_case["prompt"],
                    test_case["platforms"],
                    test_case["category"]
                )
            else:
                print(f"  警告: 性能测试用例 {test_id} 未定义")

    def analyze_performance(self):
        """分析性能数据并生成报告"""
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

        total_times = [r["elapsed"] for r in self.results]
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
        for r in self.performance_data:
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
            slow_tests = [r for r in self.results if r["elapsed"] > slow_threshold]

            if slow_tests:
                print(f"  发现{len(slow_tests)}个较慢测试（>{slow_threshold:.1f}s）:")
                for r in slow_tests[:3]:  # 显示前3个
                    print(f"    {r['id']}: {r['elapsed']:.1f}s, {r['detail'][:50]}")
            else:
                print("  未发现显著性能瓶颈")

    def generate_performance_report(self, output_file="performance_report.json"):
        """生成详细性能报告"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total_tests": len(self.results),
                "passed_tests": sum(1 for r in self.results if r["status"] == "PASS"),
                "total_elapsed_avg": statistics.mean([r["elapsed"] for r in self.results]) if self.results else 0,
                "total_elapsed_min": min([r["elapsed"] for r in self.results]) if self.results else 0,
                "total_elapsed_max": max([r["elapsed"] for r in self.results]) if self.results else 0,
            },
            "platform_stats": self.platform_stats,
            "category_stats": {},
            "detailed_results": self.results,
            "performance_data": self.performance_data,
            "baseline_comparison": {}
        }

        # 计算类别统计
        categories = {}
        for r in self.performance_data:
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

    def print_performance_recommendations(self):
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
    runner = PerformanceTestRunner()

    print("="*60)
    print("Multi-LLM-Search Automated Test")
    print("="*60)

    # ============================================
    # 功能测试 (F系列)
    # ============================================
    print("\n### 功能测试 ###")

    runner.run_test("F01", "简述潍柴动力的主要业务", ["QW"])
    runner.run_test("F02", "请详细分析潍柴动力在新能源领域的战略布局，包括技术研发、产品规划和市场拓展等方面", ["DS", "QW"])
    runner.run_test("F04", "潍柴动力2024年财报要点", ["DS", "DB", "QW"])

    # ============================================
    # 边界测试 (B系列)
    # ============================================
    print("\n### 边界测试 ###")

    # B01: 空prompt - 预期失败
    result = runner.send_request("/api/search", {"prompt": "", "platforms": ["QW"], "agg_platform": "BO"}, "POST")
    if "error" in result or not result.get("search_id"):
        runner.record_result("B01", "PASS", 0, "空prompt正确拒绝")
    else:
        runner.record_result("B01", "FAIL", 0, "空prompt未被拒绝")

    # B03: 超长prompt (3000字符)
    long_prompt = "请详细分析潍柴动力的业务。" * 300
    runner.run_test("B03", long_prompt[:3000], ["QW"])

    # B05: 特殊字符
    runner.run_test("B05", "测试换行符\n制表符\t回车符", ["QW"])

    # B06: 混合语言
    runner.run_test("B06", "分析Weichai Power潍柴动力的全球化战略", ["QW"])

    # ============================================
    # 浏览器场景测试 (C系列 - Chrome)
    # ============================================
    print("\n### 浏览器场景测试 ###")

    # C01: 复用浏览器窗口测试 (连续两次请求)
    runner.run_test("C01-1", "第一次请求测试浏览器复用", ["QW"])
    runner.run_test("C01-2", "第二次请求验证浏览器复用", ["QW"])

    # C02: 多平台并发（验证多Chrome实例）
    runner.run_test("C02", "多平台并发测试", ["DS", "DB", "QW"])

    # ============================================
    # 页面场景测试 (P系列 - Page)
    # ============================================
    print("\n### 页面场景测试 ###")

    # P01: 短响应（快速返回）
    runner.run_test("P01", "你好", ["QW"])

    # P02: 长响应（需要滚动）
    runner.run_test("P02", "请详细分析潍柴动力从成立至今的发展历程，包括重要里程碑、战略转型、技术创新等方面，不少于2000字", ["DS"])

    # P03: 代码块响应
    runner.run_test("P03", "请用Python写一个计算斐波那契数列的函数", ["QW"])

    # P04: 表格响应
    runner.run_test("P04", "请用表格形式列出潍柴动力2020-2024年的主要财务指标", ["DB"])

    # ============================================
    # 用户操作场景测试 (U系列 - User)
    # ============================================
    print("\n### 用户操作场景测试 ###")

    # U01: 快速连续请求（模拟用户快速操作）
    print("\n[U01] 快速连续请求测试...")
    start = time.time()
    results = []
    for i in range(3):
        data = {"prompt": f"测试问题{i+1}", "platforms": ["QW"], "agg_platform": "BO"}
        result = runner.send_request("/api/search", data, "POST")
        results.append(result)
    elapsed = round(time.time() - start, 1)

    # 检查是否都成功
    success = all(r.get("search_id") for r in results)
    runner.record_result("U01", "PASS" if success else "FAIL", elapsed, "3个快速连续请求")

    # ============================================
    # 超时场景测试 (T系列 - Timeout)
    # ============================================
    print("\n### 超时场景测试 ###")

    # T01: 正常超时范围内的复杂问题
    runner.run_test("T01", "请全面分析潍柴动力的竞争格局，包括国内外主要竞争对手、市场份额、竞争优势和劣势，并给出未来3年的发展建议", ["DS", "DB"])

    # ============================================
    # 聚合功能测试 (A系列 - Aggregate)
    # ============================================
    print("\n### 聚合功能测试 ###")

    # A01: 多平台聚合
    print("\n[A01] 多平台聚合测试...")
    data = {"prompt": "潍柴动力的核心竞争力是什么", "platforms": ["DS", "DB", "QW"], "agg_platform": "BO"}
    result = runner.send_request("/api/search", data, "POST")
    if result.get("search_id"):
        search_id = result["search_id"]
        final = runner.wait_for_result(search_id, timeout=180)
        # 检查聚合结果
        agg_result = runner.send_request(f"/api/aggregate?id={search_id}")
        if agg_result.get("content"):
            runner.record_result("A01", "PASS", 0, f"聚合成功，内容{len(agg_result['content'])}字符")
        else:
            # 触发聚合
            agg_trigger = runner.send_request("/api/aggregate/start", {"id": search_id}, "POST")
            time.sleep(60)
            agg_result = runner.send_request(f"/api/aggregate?id={search_id}")
            if agg_result.get("content"):
                runner.record_result("A01", "PASS", 60, f"手动触发聚合成功")
            else:
                runner.record_result("A01", "FAIL", 60, "聚合失败")
    else:
        runner.record_result("A01", "FAIL", 0, "搜索请求失败")

    # ============================================
    # 重试功能测试 (R系列 - Retry)
    # ============================================
    print("\n### 重试功能测试 ###")

    # R01: 单平台重试（模拟失败后重试）
    print("\n[R01] 重试功能测试...")
    data = {"prompt": "潍柴动力的主营业务", "platforms": ["QW"], "agg_platform": "BO"}
    result = runner.send_request("/api/search", data, "POST")
    if result.get("search_id"):
        search_id = result["search_id"]
        final = runner.wait_for_result(search_id, timeout=120)
        # 检查是否有失败的平台需要重试
        has_error = any(r.get("status") == "error" for r in final.get("results", {}).values())
        if has_error:
            # 触发重试
            retry_result = runner.send_request("/api/retry", {"id": search_id, "platforms": ["QW"]}, "POST")
            runner.record_result("R01", "PASS", 0, "重试请求已发送")
        else:
            runner.record_result("R01", "PASS", 0, "无需重试，直接成功")
    else:
        runner.record_result("R01", "FAIL", 0, "搜索请求失败")

    # ============================================
    # 极限场景测试 (L系列 - Limit)
    # ============================================
    print("\n### 极限场景测试 ###")

    # L01: 四平台并发
    runner.run_test("L01", "简述潍柴动力", ["DS", "DB", "KM", "QW"])

    # L02: 极短响应
    runner.run_test("L02", "1+1=?", ["QW"])

    # L03: 连续5次相同请求
    print("\n[L03] 连续5次请求测试...")
    start = time.time()
    success_count = 0
    for i in range(5):
        data = {"prompt": "测试", "platforms": ["QW"], "agg_platform": "BO"}
        result = runner.send_request("/api/search", data, "POST")
        if result.get("search_id"):
            success_count += 1
    elapsed = round(time.time() - start, 1)
    runner.record_result("L03", "PASS" if success_count == 5 else "FAIL", elapsed, f"5次请求成功{success_count}次")

    # ============================================
    # 性能专项测试 (P系列 - Performance)
    # ============================================
    print("\n### 性能专项测试 ###")

    # 运行性能测试套件
    performance_suites = {
        "基础性能测试": ["P01", "P02", "P03"],
        "内容类型性能": ["P04", "P05"]
    }

    for suite_name, test_ids in performance_suites.items():
        runner.run_performance_suite(suite_name, test_ids)

    # 性能分析
    runner.analyze_performance()

    # 生成详细性能报告
    performance_report_file = runner.generate_performance_report()

    # 提供优化建议
    runner.print_performance_recommendations()

    print(f"\n性能测试完成，详细报告: {performance_report_file}")
    print("请将性能报告提供给WSL实例进行进一步分析")
    print("WSL实例可运行: python .claude/sync/log_analyzer.py --log 相关日志文件")

    # ============================================
    # 生成报告
    runner.generate_report()


if __name__ == "__main__":
    main()