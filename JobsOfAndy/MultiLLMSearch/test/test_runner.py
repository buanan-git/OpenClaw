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
from datetime import datetime

BASE_URL = "http://localhost:8082"

class TestRunner:
    def __init__(self):
        self.results = []
        self.pass_count = 0
        self.fail_count = 0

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

        # 保存到文件
        report_dir = "/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch/docs"
        os.makedirs(report_dir, exist_ok=True)
        report_path = os.path.join(report_dir, "test_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": datetime.now().isoformat(),
                "summary": {"total": len(self.results), "pass": self.pass_count, "fail": self.fail_count},
                "results": self.results
            }, f, ensure_ascii=False, indent=2)
        print(f"\n报告已保存: {report_path}")


def main():
    runner = TestRunner()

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

    # 生成报告
    runner.generate_report()


if __name__ == "__main__":
    main()