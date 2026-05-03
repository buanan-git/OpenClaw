#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
智能上下文管理器 - 集成/compact建议和子代理协调

功能:
1. Token使用监控和预测
2. 自动/compact建议
3. 子代理任务分配和协调
4. 上下文优化决策

使用方式:
python smart_context_manager.py --mode monitor --threshold 70000
"""

import json
import time
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
import re

class SmartContextManager:
    """智能上下文管理器"""

    def __init__(self, token_threshold: int = 70000, compact_threshold: int = 70000):
        """
        初始化管理器

        Args:
            token_threshold: Token警告阈值
            compact_threshold: /compact建议阈值
        """
        self.token_threshold = token_threshold
        self.compact_threshold = compact_threshold
        self.conversation_history = []
        self.agent_tasks = []
        self.token_usage_history = []

    def estimate_tokens(self, text: str) -> int:
        """估算文本token数量（简化版）"""
        if not text:
            return 0

        # 使用与token_segmenter.py一致的算法
        chinese_chars = len(re.findall(r'[一-鿿]', text))
        english_letters = len(re.findall(r'[a-zA-Z]', text))
        digits = len(re.findall(r'\d', text))
        punctuation = len(re.findall(r'[^\w\s一-鿿]', text))
        whitespace = len(re.findall(r'\s', text))

        tokens = (
            chinese_chars * 1.3 +
            (english_letters + digits) * 0.25 +
            punctuation * 0.3 +
            whitespace * 0.5
        )

        return int(tokens * 1.1) + 10

    def add_conversation_turn(self, role: str, content: str):
        """添加对话轮次到历史"""
        tokens = self.estimate_tokens(content)
        turn = {
            "role": role,
            "content": content[:100] + "..." if len(content) > 100 else content,
            "tokens": tokens,
            "timestamp": datetime.now().isoformat()
        }
        self.conversation_history.append(turn)

        # 记录token使用
        self.token_usage_history.append({
            "timestamp": datetime.now().isoformat(),
            "tokens": tokens,
            "role": role
        })

        return tokens

    def get_total_tokens(self) -> int:
        """获取总token使用量"""
        return sum(turn["tokens"] for turn in self.conversation_history)

    def check_compact_suggestion(self) -> Optional[Dict[str, Any]]:
        """检查是否需要建议/compact"""
        total_tokens = self.get_total_tokens()

        if total_tokens > self.compact_threshold:
            return {
                "action": "suggest_compact",
                "message": f"对话历史约{total_tokens:,} tokens，超过阈值{self.compact_threshold:,}",
                "suggestion": "建议执行 `/compact` 命令压缩上下文",
                "estimated_savings": f"压缩后可减少约{total_tokens - 30000:,} tokens",
                "urgency": "high" if total_tokens > 80000 else "medium"
            }

        # 检查对话轮次数量
        if len(self.conversation_history) > 20:
            return {
                "action": "suggest_compact",
                "message": f"对话历史{len(self.conversation_history)}轮，可能包含冗余信息",
                "suggestion": "考虑执行 `/compact` 清理历史",
                "urgency": "low"
            }

        return None

    def analyze_task_complexity(self, task_description: str) -> Dict[str, Any]:
        """分析任务复杂度"""
        tokens = self.estimate_tokens(task_description)

        # 基于关键词的复杂度评估
        complexity_keywords = {
            "high": ["分析", "调试", "重构", "优化", "性能", "测试", "验证"],
            "medium": ["修改", "更新", "添加", "实现", "集成"],
            "low": ["查看", "检查", "搜索", "查找"]
        }

        complexity = "low"
        for level, keywords in complexity_keywords.items():
            if any(keyword in task_description for keyword in keywords):
                complexity = level
                break

        # 基于token数量的调整
        if tokens > 500:
            complexity = "high"
        elif tokens > 200:
            complexity = "medium"

        return {
            "estimated_tokens": tokens,
            "complexity": complexity,
            "suggested_approach": self._get_suggested_approach(complexity, tokens)
        }

    def _get_suggested_approach(self, complexity: str, tokens: int) -> str:
        """获取建议的执行方法"""
        if complexity == "high" or tokens > 300:
            return "使用子代理并行探索 + 主代理协调"
        elif complexity == "medium" or tokens > 100:
            return "使用单个子代理探索 + 主代理执行"
        else:
            return "主代理直接执行"

    def plan_subagent_coordination(self, main_task: str, subtasks: List[Dict]) -> Dict[str, Any]:
        """规划子代理协调"""

        coordination_plan = {
            "main_task": main_task,
            "subtasks": [],
            "total_estimated_tokens": 0,
            "parallel_groups": [],
            "sequential_steps": []
        }

        # 分析子任务
        for i, subtask in enumerate(subtasks):
            task_analysis = self.analyze_task_complexity(subtask["description"])

            subtask_plan = {
                "id": i,
                "description": subtask["description"],
                "type": subtask.get("type", "exploration"),
                "complexity": task_analysis["complexity"],
                "estimated_tokens": task_analysis["estimated_tokens"],
                "suggested_agent": "Explore" if subtask.get("type") == "exploration" else "general-purpose",
                "dependencies": subtask.get("dependencies", [])
            }

            coordination_plan["subtasks"].append(subtask_plan)
            coordination_plan["total_estimated_tokens"] += task_analysis["estimated_tokens"]

        # 创建并行组（无依赖关系的任务）
        independent_tasks = [t for t in coordination_plan["subtasks"] if not t["dependencies"]]
        if independent_tasks:
            coordination_plan["parallel_groups"].append({
                "name": "并行探索组",
                "tasks": [t["id"] for t in independent_tasks],
                "estimated_time": "同时执行"
            })

        # 创建顺序步骤（有依赖关系的任务）
        dependent_tasks = [t for t in coordination_plan["subtasks"] if t["dependencies"]]
        for task in dependent_tasks:
            coordination_plan["sequential_steps"].append({
                "task_id": task["id"],
                "description": task["description"],
                "dependencies": task["dependencies"],
                "order": len(coordination_plan["sequential_steps"]) + 1
            })

        # 添加compact建议如果总token较多
        if coordination_plan["total_estimated_tokens"] > 50000:
            coordination_plan["compact_suggestion"] = {
                "message": "总估算token超过50K，建议任务前执行 `/compact`",
                "urgency": "medium"
            }

        return coordination_plan

    def generate_optimization_report(self) -> Dict[str, Any]:
        """生成优化报告"""
        total_tokens = self.get_total_tokens()
        avg_tokens_per_turn = total_tokens / len(self.conversation_history) if self.conversation_history else 0

        # 分析token使用模式
        user_tokens = sum(t["tokens"] for t in self.conversation_history if t["role"] == "user")
        assistant_tokens = sum(t["tokens"] for t in self.conversation_history if t["role"] == "assistant")

        report = {
            "timestamp": datetime.now().isoformat(),
            "conversation_stats": {
                "total_turns": len(self.conversation_history),
                "total_tokens": total_tokens,
                "avg_tokens_per_turn": round(avg_tokens_per_turn, 1),
                "user_tokens": user_tokens,
                "assistant_tokens": assistant_tokens,
                "user_percentage": round(user_tokens / total_tokens * 100, 1) if total_tokens > 0 else 0
            },
            "threshold_analysis": {
                "token_threshold": self.token_threshold,
                "compact_threshold": self.compact_threshold,
                "current_vs_threshold": total_tokens - self.compact_threshold,
                "threshold_percentage": round(total_tokens / self.compact_threshold * 100, 1) if self.compact_threshold > 0 else 0
            },
            "optimization_suggestions": []
        }

        # 添加建议
        compact_suggestion = self.check_compact_suggestion()
        if compact_suggestion:
            report["optimization_suggestions"].append({
                "type": "compact",
                "priority": compact_suggestion["urgency"],
                "message": compact_suggestion["suggestion"]
            })

        if avg_tokens_per_turn > 1000:
            report["optimization_suggestions"].append({
                "type": "summarization",
                "priority": "medium",
                "message": "平均每轮对话token较高，建议更多使用摘要"
            })

        if user_tokens > assistant_tokens * 2:
            report["optimization_suggestions"].append({
                "type": "response_brevity",
                "priority": "low",
                "message": "用户输入token显著多于助手响应，可优化响应简洁度"
            })

        return report

    def monitor_conversation(self, interval_seconds: int = 60):
        """监控对话（模拟函数）"""
        print(f"开始监控对话，检查间隔: {interval_seconds}秒")
        print(f"Token阈值: {self.token_threshold:,}, Compact阈值: {self.compact_threshold:,}")

        try:
            while True:
                total_tokens = self.get_total_tokens()
                print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 当前token: {total_tokens:,}")

                # 检查compact建议
                suggestion = self.check_compact_suggestion()
                if suggestion:
                    print(f"  [WARNING] {suggestion['message']}")
                    print(f"  [TIP] {suggestion['suggestion']}")

                # 生成报告
                if len(self.conversation_history) % 5 == 0:
                    report = self.generate_optimization_report()
                    print(f"  [STATS] 对话统计: {report['conversation_stats']['total_turns']}轮, "
                          f"平均{report['conversation_stats']['avg_tokens_per_turn']:.0f}tokens/轮")

                time.sleep(interval_seconds)

        except KeyboardInterrupt:
            print("\n监控停止")
            final_report = self.generate_optimization_report()
            print(f"\n最终报告:")
            print(f"- 总对话轮次: {final_report['conversation_stats']['total_turns']}")
            print(f"- 总token使用: {final_report['conversation_stats']['total_tokens']:,}")
            print(f"- 优化建议: {len(final_report['optimization_suggestions'])}条")


# 使用示例
def example_usage():
    """使用示例"""
    manager = SmartContextManager(token_threshold=70000, compact_threshold=70000)

    # 模拟对话
    manager.add_conversation_turn("user", "请分析MultiLLMSearch项目的性能测试代码")
    manager.add_conversation_turn("assistant", "正在分析test_runner.py中的PerformanceTestRunner类...")

    # 检查compact建议
    suggestion = manager.check_compact_suggestion()
    if suggestion:
        print(f"建议: {suggestion['suggestion']}")

    # 分析任务复杂度
    task = "查找并分析所有与token处理相关的文件，包括token_segmenter.py、claude_token_hook.py等"
    analysis = manager.analyze_task_complexity(task)
    print(f"任务复杂度: {analysis['complexity']}, 建议方法: {analysis['suggested_approach']}")

    # 规划子代理协调
    subtasks = [
        {"description": "搜索token_segmenter.py及相关token处理模块", "type": "exploration"},
        {"description": "分析claude_token_hook.py的UserPromptSubmit集成", "type": "exploration"},
        {"description": "检查所有自动化脚本的token检查集成", "type": "exploration", "dependencies": [0, 1]}
    ]

    plan = manager.plan_subagent_coordination("token优化方案验证", subtasks)
    print(f"协调计划: {len(plan['subtasks'])}个子任务，{len(plan['parallel_groups'])}个并行组")

    # 生成报告
    report = manager.generate_optimization_report()
    print(f"优化报告生成: {len(report['optimization_suggestions'])}条建议")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="智能上下文管理器")
    parser.add_argument("--mode", choices=["monitor", "analyze", "example"], default="example",
                       help="运行模式")
    parser.add_argument("--threshold", type=int, default=70000,
                       help="Token阈值")
    parser.add_argument("--compact-threshold", type=int, default=70000,
                       help="Compact建议阈值")
    parser.add_argument("--interval", type=int, default=60,
                       help="监控间隔(秒)")

    args = parser.parse_args()

    manager = SmartContextManager(token_threshold=args.threshold,
                                 compact_threshold=args.compact_threshold)

    if args.mode == "monitor":
        manager.monitor_conversation(args.interval)
    elif args.mode == "analyze":
        # 分析示例任务
        task = "验证token优化方案在协同测试中的效果"
        analysis = manager.analyze_task_complexity(task)
        print(f"任务分析: {json.dumps(analysis, indent=2, ensure_ascii=False)}")
    else:
        example_usage()