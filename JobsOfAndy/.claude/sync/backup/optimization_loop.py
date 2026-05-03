#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude实例优化循环管理器

功能：
1. 管理完整的双向优化循环
2. 协调状态管理、log分析和代码修改
3. 基于历史记忆进行决策
4. 控制循环持续优化

使用方式：
python optimization_loop.py --mode wsl|windows --cycles <最大循环次数>
"""

import os
import sys
import json
import time
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# 导入自定义模块
sys.path.insert(0, str(Path(__file__).parent))

try:
    from claude_sync_manager import ClaudeSyncManager
    from log_analyzer import LogAnalyzer
    from analysis_document_manager import AnalysisDocumentManager
except ImportError as e:
    print(f"导入模块失败: {e}")
    print("请确保claude_sync_manager.py、log_analyzer.py和analysis_document_manager.py在同一目录")
    sys.exit(1)

class OptimizationLoopManager:
    """优化循环管理器"""

    def __init__(self, mode: str = "wsl", max_cycles: int = 5):
        """
        初始化管理器

        Args:
            mode: 实例模式，'wsl' 或 'windows'
            max_cycles: 最大循环次数
        """
        self.mode = mode
        self.max_cycles = max_cycles
        self.current_cycle = 0
        self.instance_id = f"{mode}_claude"

        # 初始化组件
        self.sync_manager = ClaudeSyncManager(mode=mode)
        self.log_analyzer = LogAnalyzer()
        self.doc_manager = AnalysisDocumentManager()

        # 工作目录
        self.project_root = Path("/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch")
        self.logs_dir = self.project_root / "logs"
        self.scripts_dir = self.project_root / "scripts"
        self.test_dir = self.project_root / "test"

        # 状态跟踪
        self.state_history = []
        self.analysis_results = []
        self.modifications_made = []

    def run_optimization_loop(self):
        """运行优化循环"""
        print(f"开始优化循环 (模式: {self.mode}, 最大循环: {self.max_cycles})")
        print("=" * 60)

        try:
            while self.current_cycle < self.max_cycles:
                self.current_cycle += 1
                print(f"\n[循环 {self.current_cycle}/{self.max_cycles}]")

                if not self._run_single_cycle():
                    print(f"循环 {self.current_cycle} 失败，停止优化")
                    break

                print(f"循环 {self.current_cycle} 完成")
                time.sleep(5)  # 循环间隔

            print(f"\n优化循环完成，共执行 {self.current_cycle} 个循环")

        except KeyboardInterrupt:
            print("\n用户中断优化循环")
        except Exception as e:
            print(f"优化循环异常: {e}")
            import traceback
            traceback.print_exc()

    def _run_single_cycle(self) -> bool:
        """运行单个优化循环"""
        try:
            # 阶段1: 检查对方状态
            print("阶段1: 检查对方状态...")
            other_status = self.sync_manager.check_other_status()
            if not other_status:
                print("  无法读取对方状态")
                return False

            print(f"  对方状态: {other_status.get('task_status')}")
            print(f"  对方任务: {other_status.get('current_task')}")

            # 根据对方状态决定行动
            other_task_status = other_status.get("task_status", "")

            if self.mode == "wsl":
                # WSL实例逻辑
                if other_task_status == "test_completed":
                    return self._wsl_handle_test_complete(other_status)
                elif other_task_status == "code_modified":
                    return self._wsl_handle_code_modified(other_status)
                else:
                    print(f"  未知或无需处理的状态: {other_task_status}")
                    return self._wsl_default_action()

            elif self.mode == "windows":
                # Windows实例逻辑
                if other_task_status == "code_modified":
                    return self._windows_handle_code_modified(other_status)
                elif other_task_status == "analysis_complete":
                    return self._windows_handle_analysis_complete(other_status)
                else:
                    print(f"  未知或无需处理的状态: {other_task_status}")
                    return self._windows_default_action()

            return True

        except Exception as e:
            print(f"循环执行失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def _wsl_handle_test_complete(self, other_status: Dict[str, Any]) -> bool:
        """WSL处理测试完成状态"""
        print("阶段2: 处理测试完成状态...")

        # 获取测试log路径
        test_execution = other_status.get("test_execution", {})
        log_path = test_execution.get("wsl_log_path") or test_execution.get("log_file_path")

        if not log_path:
            print("  未找到log文件路径")
            return False

        # 分析log
        print(f"  分析log文件: {log_path}")
        analysis = self.log_analyzer.analyze_log(log_path)

        if not analysis.get("success", False):
            print(f"  log分析失败: {analysis.get('error', '未知错误')}")
            return False

        # 保存分析结果
        analysis_file = Path(self.sync_manager.my_status_file).parent / f"analysis_cycle_{self.current_cycle}.json"
        with open(analysis_file, 'w', encoding='utf-8') as f:
            json.dump(analysis, f, indent=2, ensure_ascii=False)

        self.analysis_results.append(analysis)

        # 更新状态
        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "analysis_complete",
            "task_status": "analysis_complete",
            "last_update": f"完成log分析，发现{len(analysis['errors_found'])}个错误，根本原因: {analysis['root_cause_analysis']}",
            "next_action": "基于分析结果修改代码",
            "analysis_result": {
                "log_file": log_path,
                "root_cause": analysis["root_cause_analysis"],
                "error_count": len(analysis["errors_found"]),
                "priority": analysis["priority"],
                "solutions": analysis["recommended_solutions"],
                "analysis_file": str(analysis_file)
            }
        })

        self.sync_manager.write_status(new_status)
        print(f"  分析完成，根本原因: {analysis['root_cause_analysis']}")
        print(f"  已更新状态为: analysis_complete")

        return True

    def _wsl_handle_code_modified(self, other_status: Dict[str, Any]) -> bool:
        """WSL处理代码修改状态（通常由Windows触发）"""
        print("阶段2: 处理代码修改状态...")

        # 这里应该实现基于分析的代码修改
        # 暂时只更新状态
        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "reviewing_changes",
            "task_status": "in_progress",
            "last_update": f"检测到代码修改，开始评审",
            "next_action": "评审修改内容并准备测试"
        })

        self.sync_manager.write_status(new_status)
        print("  已开始评审代码修改")

        return True

    def _wsl_default_action(self) -> bool:
        """WSL默认行动"""
        print("执行默认行动: 监控状态...")

        # 更新状态
        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "monitoring",
            "task_status": "in_progress",
            "last_update": "监控通信状态，等待对方动作",
            "next_action": "继续监控状态变化"
        })

        self.sync_manager.write_status(new_status)
        return True

    def _windows_handle_code_modified(self, other_status: Dict[str, Any]) -> bool:
        """Windows处理代码修改状态"""
        print("阶段2: 处理代码修改状态...")

        # 运行测试
        print("  运行测试...")
        test_result = self._run_tests()

        # 更新状态
        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "test_completed",
            "task_status": "test_completed",
            "last_update": f"测试完成，结果: {test_result['summary']}",
            "next_action": "等待WSL实例分析结果",
            "test_execution": {
                "test_files": test_result.get("test_files", []),
                "test_results": test_result.get("results", {}),
                "log_file_path": test_result.get("log_file", ""),
                "wsl_log_path": test_result.get("wsl_log_path", ""),
                "execution_time": test_result.get("execution_time", "")
            }
        })

        self.sync_manager.write_status(new_status)
        print(f"  测试完成: {test_result['summary']}")

        return True

    def _windows_handle_analysis_complete(self, other_status: Dict[str, Any]) -> bool:
        """Windows处理分析完成状态"""
        print("阶段2: 处理分析完成状态...")

        # 等待WSL实施解决方案
        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "awaiting_implementation",
            "task_status": "pending",
            "last_update": "检测到分析完成，等待WSL实施解决方案",
            "next_action": "等待代码修改"
        })

        self.sync_manager.write_status(new_status)
        print("  等待WSL实施解决方案")

        return True

    def _windows_default_action(self) -> bool:
        """Windows默认行动"""
        print("执行默认行动: 监控状态...")

        new_status = self.sync_manager.read_status(self.sync_manager.my_status_file)
        new_status.update({
            "current_task": "monitoring",
            "task_status": "in_progress",
            "last_update": "监控通信状态，等待对方动作",
            "next_action": "继续监控状态变化"
        })

        self.sync_manager.write_status(new_status)
        return True

    def _run_tests(self) -> Dict[str, Any]:
        """运行测试（简化版）"""
        # 这里应该实现实际的测试运行
        # 暂时返回模拟结果

        log_file = self.logs_dir / f"test_cycle_{self.current_cycle}.log"
        wsl_log_path = str(log_file)
        windows_log_path = f"D:\\OpenClaw\\JobsOfAndy\\MultiLLMSearch\\logs\\test_cycle_{self.current_cycle}.log"

        # 创建模拟log文件
        log_file.parent.mkdir(exist_ok=True)
        with open(log_file, 'w') as f:
            f.write(f"测试执行日志 - 循环 {self.current_cycle}\n")
            f.write(f"时间: {datetime.now().isoformat()}\n")
            f.write("状态: 模拟测试完成\n")

        return {
            "success": True,
            "summary": "模拟测试完成",
            "test_files": ["test_runner.py", "test_claude_models.py"],
            "results": {"passed": 8, "failed": 2, "skipped": 1, "total": 11},
            "log_file": windows_log_path,
            "wsl_log_path": wsl_log_path,
            "execution_time": "15.3s"
        }

    def generate_summary_report(self) -> str:
        """生成优化循环总结报告"""
        report_lines = [
            "# Claude实例优化循环总结报告",
            f"生成时间: {datetime.now().isoformat()}",
            f"实例模式: {self.mode}",
            f"执行循环: {self.current_cycle}/{self.max_cycles}",
            "",
            "## 状态历史",
        ]

        for i, state in enumerate(self.state_history[-5:], 1):  # 最近5个状态
            report_lines.append(f"### 状态{i}:")
            report_lines.append(f"- 任务: {state.get('current_task', 'unknown')}")
            report_lines.append(f"- 状态: {state.get('task_status', 'unknown')}")
            report_lines.append(f"- 时间: {state.get('timestamp', 'unknown')}")
            report_lines.append("")

        if self.analysis_results:
            report_lines.extend([
                "## 分析结果",
                f"共进行 {len(self.analysis_results)} 次分析"
            ])

            for i, analysis in enumerate(self.analysis_results, 1):
                report_lines.append(f"### 分析{i}:")
                report_lines.append(f"- 错误数: {len(analysis['errors_found'])}")
                report_lines.append(f"- 根本原因: {analysis['root_cause_analysis']}")
                report_lines.append(f"- 优先级: {analysis['priority']}")
                report_lines.append("")

        if self.modifications_made:
            report_lines.extend([
                "## 代码修改",
                f"共进行 {len(self.modifications_made)} 次修改"
            ])

            for i, mod in enumerate(self.modifications_made, 1):
                report_lines.append(f"### 修改{i}:")
                report_lines.append(f"- 文件: {', '.join(mod.get('files', []))}")
                report_lines.append(f"- 摘要: {mod.get('summary', '')}")
                report_lines.append("")

        report_lines.extend([
            "## 建议",
            "1. 继续优化循环以提高代码质量",
            "2. 完善测试覆盖和自动化",
            "3. 加强两个实例间的协作",
            "",
            "*报告生成: OptimizationLoopManager*"
        ])

        return "\n".join(report_lines)

def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="Claude实例优化循环管理器")
    parser.add_argument("--mode", choices=["wsl", "windows"], default="wsl",
                       help="实例模式 (wsl 或 windows)")
    parser.add_argument("--cycles", type=int, default=5,
                       help="最大循环次数")
    parser.add_argument("--action", choices=["run", "summary", "test"],
                       default="run", help="执行动作")
    parser.add_argument("--log", type=str, help="测试用log文件路径")

    args = parser.parse_args()

    manager = OptimizationLoopManager(mode=args.mode, max_cycles=args.cycles)

    if args.action == "run":
        manager.run_optimization_loop()

        # 生成总结报告
        report = manager.generate_summary_report()
        report_file = Path(__file__).parent / f"optimization_summary_cycle_{manager.current_cycle}.md"
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"\n总结报告已保存到: {report_file}")

    elif args.action == "summary":
        report = manager.generate_summary_report()
        print(report)

    elif args.action == "test":
        if args.log:
            print(f"测试log分析: {args.log}")
            analysis = manager.log_analyzer.analyze_log(args.log)
            if analysis.get("success"):
                print(json.dumps(analysis, indent=2, ensure_ascii=False))
            else:
                print(f"分析失败: {analysis.get('error')}")
        else:
            print("请提供log文件路径: --log <路径>")

if __name__ == "__main__":
    main()