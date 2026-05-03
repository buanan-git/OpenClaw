#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude实例log分析工具

功能：
1. 解析测试log文件
2. 分析失败原因和根本原因
3. 生成解决方案建议
4. 参考历史记忆进行优化

使用方式：
python log_analyzer.py --log <log文件路径> --output <分析结果路径>
"""

import os
import sys
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import argparse

class LogAnalyzer:
    """Log分析器"""

    def __init__(self, memory_dir: str = None):
        """
        初始化分析器

        Args:
            memory_dir: 记忆目录路径
        """
        self.memory_dir = memory_dir
        if memory_dir:
            self.memory_dir = Path(memory_dir)
        else:
            # 默认记忆目录
            self.memory_dir = Path("/home/baa/.claude/projects/-mnt-d-OpenClaw/memory/")

        # 常见错误模式
        self.error_patterns = {
            "import_error": r"ImportError|ModuleNotFoundError",
            "connection_error": r"ConnectionError|Timeout|refused",
            "authentication_error": r"AuthenticationError|401|403|Unauthorized",
            "resource_error": r"MemoryError|ResourceExhausted|out of memory",
            "syntax_error": r"SyntaxError|IndentationError",
            "type_error": r"TypeError|AttributeError",
            "key_error": r"KeyError|IndexError",
            "file_error": r"FileNotFoundError|PermissionError",
            "webdriver_error": r"WebDriverException|NoSuchElement|TimeoutException",
            "api_error": r"APIError|RateLimit|QuotaExceeded"
        }

        # 解决方案模板
        self.solution_templates = {
            "import_error": "修复导入错误：检查模块安装或添加缺失依赖",
            "connection_error": "解决连接问题：检查网络、代理设置或服务状态",
            "authentication_error": "修复认证问题：更新API密钥或检查权限",
            "resource_error": "优化资源使用：减少内存占用或增加资源限制",
            "syntax_error": "修复语法错误：检查代码语法和缩进",
            "type_error": "修复类型错误：检查变量类型和函数参数",
            "key_error": "修复键/索引错误：检查字典键或列表索引",
            "file_error": "解决文件问题：检查文件路径和权限",
            "webdriver_error": "修复浏览器自动化问题：更新WebDriver或调整等待时间",
            "api_error": "解决API问题：检查API限制或请求格式"
        }

    def load_memory(self) -> Dict[str, Any]:
        """加载历史记忆"""
        memory = {
            "patterns": [],
            "solutions": [],
            "preferences": {}
        }

        try:
            # 加载MEMORY.md
            memory_file = self.memory_dir / "MEMORY.md"
            if memory_file.exists():
                with open(memory_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                    memory["raw_memory"] = content[:1000]  # 只取前1000字符

            # 加载其他记忆文件
            for file in self.memory_dir.glob("*.md"):
                if file.name != "MEMORY.md":
                    memory["patterns"].append(file.name)
        except Exception as e:
            print(f"加载记忆失败: {e}")

        return memory

    def analyze_log(self, log_path: str) -> Dict[str, Any]:
        """
        分析log文件

        Args:
            log_path: log文件路径

        Returns:
            分析结果
        """
        try:
            with open(log_path, 'r', encoding='utf-8') as f:
                log_content = f.read()
        except Exception as e:
            return {
                "success": False,
                "error": f"读取log文件失败: {e}",
                "log_path": log_path
            }

        # 基础分析
        analysis = {
            "success": True,
            "log_path": log_path,
            "file_size": len(log_content),
            "line_count": log_content.count('\n') + 1,
            "timestamp": datetime.now().isoformat(),
            "errors_found": [],
            "warnings_found": [],
            "patterns_detected": [],
            "root_cause_analysis": "",
            "recommended_solutions": [],
            "priority": "medium"
        }

        # 分割行
        lines = log_content.split('\n')

        # 检测错误和警告
        error_lines = []
        warning_lines = []

        for i, line in enumerate(lines):
            line_lower = line.lower()

            # 检测错误行
            if any(keyword in line_lower for keyword in ["error", "exception", "traceback", "failed", "failure"]):
                error_lines.append({
                    "line_number": i + 1,
                    "content": line[:200],  # 截断长行
                    "context": self._get_context(lines, i, 2)
                })

            # 检测警告行
            elif any(keyword in line_lower for keyword in ["warning", "deprecated", "deprecation"]):
                warning_lines.append({
                    "line_number": i + 1,
                    "content": line[:200],
                    "context": self._get_context(lines, i, 2)
                })

        analysis["errors_found"] = error_lines[:10]  # 最多10个错误
        analysis["warnings_found"] = warning_lines[:10]

        # 检测错误模式
        detected_patterns = []
        for pattern_name, pattern_regex in self.error_patterns.items():
            if re.search(pattern_regex, log_content, re.IGNORECASE):
                detected_patterns.append(pattern_name)

        analysis["patterns_detected"] = detected_patterns

        # 根本原因分析
        root_cause = self._analyze_root_cause(error_lines, detected_patterns)
        analysis["root_cause_analysis"] = root_cause

        # 生成解决方案
        solutions = self._generate_solutions(detected_patterns, error_lines, root_cause)
        analysis["recommended_solutions"] = solutions

        # 确定优先级
        if len(error_lines) > 5 or any(p in detected_patterns for p in ["resource_error", "api_error", "authentication_error"]):
            analysis["priority"] = "high"
        elif len(error_lines) > 0:
            analysis["priority"] = "medium"
        else:
            analysis["priority"] = "low"

        return analysis

    def _get_context(self, lines: List[str], index: int, context_lines: int = 2) -> List[str]:
        """获取上下文行"""
        start = max(0, index - context_lines)
        end = min(len(lines), index + context_lines + 1)
        return [
            {
                "line_number": i + 1,
                "content": lines[i][:200] if i != index else f">>> {lines[i][:200]}"
            }
            for i in range(start, end)
        ]

    def _analyze_root_cause(self, error_lines: List[Dict], patterns: List[str]) -> str:
        """分析根本原因"""
        if not error_lines:
            return "未发现明显错误"

        # 根据错误模式判断
        if "import_error" in patterns:
            return "依赖模块缺失或路径配置错误"
        elif "connection_error" in patterns:
            return "网络连接问题或服务不可达"
        elif "authentication_error" in patterns:
            return "认证信息失效或权限不足"
        elif "resource_error" in patterns:
            return "系统资源不足（内存、磁盘等）"
        elif "syntax_error" in patterns:
            return "代码语法错误"
        elif "api_error" in patterns:
            return "API调用失败或超出限制"
        elif "webdriver_error" in patterns:
            return "浏览器自动化组件故障"

        # 根据错误内容判断
        first_error = error_lines[0]["content"].lower()
        if "timeout" in first_error:
            return "操作超时，可能需要调整超时设置或优化性能"
        elif "memory" in first_error:
            return "内存不足，需要优化内存使用或增加资源"
        elif "file" in first_error and "not found" in first_error:
            return "文件路径错误或文件不存在"
        elif "permission" in first_error:
            return "权限不足，需要检查文件系统权限"

        return "未知错误，需要进一步调试"

    def _generate_solutions(self, patterns: List[str], error_lines: List[Dict], root_cause: str) -> List[Dict]:
        """生成解决方案"""
        solutions = []

        # 基于错误模式的解决方案
        for pattern in patterns:
            if pattern in self.solution_templates:
                solutions.append({
                    "type": "pattern_based",
                    "pattern": pattern,
                    "description": self.solution_templates[pattern],
                    "actions": [
                        f"检查并修复{pattern}相关代码",
                        "验证修复后的功能"
                    ]
                })

        # 基于根本原因的解决方案
        if "依赖" in root_cause or "导入" in root_cause:
            solutions.append({
                "type": "dependency_fix",
                "description": "更新依赖配置",
                "actions": [
                    "检查requirements.txt或pyproject.toml",
                    "安装缺失的包: pip install -r requirements.txt",
                    "验证导入语句是否正确"
                ]
            })
        elif "网络" in root_cause or "连接" in root_cause:
            solutions.append({
                "type": "network_fix",
                "description": "修复网络连接问题",
                "actions": [
                    "检查网络连接和代理设置",
                    "验证目标服务是否可达",
                    "增加连接超时时间"
                ]
            })
        elif "内存" in root_cause or "资源" in root_cause:
            solutions.append({
                "type": "resource_optimization",
                "description": "优化资源使用",
                "actions": [
                    "检查内存泄漏",
                    "优化大数据结构的使用",
                    "增加系统资源限制"
                ]
            })

        # 通用解决方案
        if not solutions:
            solutions.append({
                "type": "general_debugging",
                "description": "通用调试步骤",
                "actions": [
                    "检查错误堆栈跟踪",
                    "验证输入数据和配置",
                    "逐步调试问题代码",
                    "查看相关文档和记忆记录"
                ]
            })

        return solutions

    def generate_report(self, analysis: Dict[str, Any], output_path: str = None) -> str:
        """生成分析报告"""
        report_lines = [
            "# Log分析报告",
            f"生成时间: {analysis['timestamp']}",
            f"Log文件: {analysis['log_path']}",
            f"文件大小: {analysis['file_size']} 字节, 行数: {analysis['line_count']}",
            "",
            "## 错误统计",
            f"- 发现错误: {len(analysis['errors_found'])} 个",
            f"- 发现警告: {len(analysis['warnings_found'])} 个",
            f"- 检测模式: {', '.join(analysis['patterns_detected'])}",
            f"- 优先级: {analysis['priority']}",
            "",
            "## 根本原因分析",
            analysis['root_cause_analysis'],
            "",
            "## 推荐解决方案"
        ]

        for i, solution in enumerate(analysis['recommended_solutions'], 1):
            report_lines.extend([
                f"### 方案{i}: {solution['description']}",
                f"类型: {solution['type']}"
            ])
            if 'pattern' in solution:
                report_lines.append(f"模式: {solution['pattern']}")

            report_lines.append("**实施步骤:**")
            for j, action in enumerate(solution['actions'], 1):
                report_lines.append(f"{j}. {action}")
            report_lines.append("")

        report_lines.extend([
            "## 详细错误信息",
            "（前10个错误）"
        ])

        for error in analysis['errors_found']:
            report_lines.extend([
                f"### 行 {error['line_number']}",
                f"内容: {error['content']}",
                "上下文:"
            ])
            for ctx in error['context']:
                report_lines.append(f"  {ctx['line_number']}: {ctx['content']}")
            report_lines.append("")

        report = "\n".join(report_lines)

        # 输出到文件
        if output_path:
            try:
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(report)
                print(f"报告已保存到: {output_path}")
            except Exception as e:
                print(f"保存报告失败: {e}")

        return report

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="Claude实例log分析工具")
    parser.add_argument("--log", type=str, required=True, help="log文件路径")
    parser.add_argument("--output", type=str, help="输出报告路径")
    parser.add_argument("--memory-dir", type=str, help="记忆目录路径")
    parser.add_argument("--json", action="store_true", help="输出JSON格式")

    args = parser.parse_args()

    analyzer = LogAnalyzer(memory_dir=args.memory_dir)

    # 分析log
    print(f"分析log文件: {args.log}")
    analysis = analyzer.analyze_log(args.log)

    if not analysis["success"]:
        print(f"分析失败: {analysis['error']}")
        sys.exit(1)

    if args.json:
        # 输出JSON格式
        print(json.dumps(analysis, indent=2, ensure_ascii=False))
    else:
        # 输出报告
        report = analyzer.generate_report(analysis, args.output)
        if not args.output:
            print("\n" + "="*60)
            print(report)
            print("="*60)

    # 输出摘要
    print(f"\n摘要:")
    print(f"  错误数: {len(analysis['errors_found'])}")
    print(f"  警告数: {len(analysis['warnings_found'])}")
    print(f"  根本原因: {analysis['root_cause_analysis']}")
    print(f"  优先级: {analysis['priority']}")
    print(f"  解决方案数: {len(analysis['recommended_solutions'])}")

if __name__ == "__main__":
    main()