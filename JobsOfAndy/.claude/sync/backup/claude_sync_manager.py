#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude实例双向通信状态管理器

功能：
1. 读取和写入状态文件
2. 检测对方状态变化
3. 根据状态执行相应操作
4. 维护优化循环

使用方式：
python claude_sync_manager.py --mode wsl|windows --action check|update|respond

依赖：标准库
"""

import os
import sys
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional, List

# 路径配置
# 脚本位于 .claude/sync/，需要向上三级到达 JobsOfAndy 目录
if "__file__" in globals():
    script_dir = Path(__file__).parent  # .claude/sync/
    BASE_DIR = script_dir.parent.parent  # JobsOfAndy目录
else:
    # 回退到已知的工作目录
    BASE_DIR = Path("/mnt/d/OpenClaw/JobsOfAndy")

SYNC_DIR = BASE_DIR / ".claude" / "sync"

# 确保同步目录存在
SYNC_DIR.mkdir(parents=True, exist_ok=True)

# 状态文件路径
WSL_STATUS_FILE = SYNC_DIR / "wsl_status.json"
WINDOWS_STATUS_FILE = SYNC_DIR / "windows_status.json"
COMMUNICATION_LOG = SYNC_DIR / "communication.log"
SHARED_TASKS_FILE = SYNC_DIR / "shared_tasks.json"

class ClaudeSyncManager:
    """Claude实例同步管理器"""

    def __init__(self, mode: str = "wsl"):
        """
        初始化管理器

        Args:
            mode: 实例模式，'wsl' 或 'windows'
        """
        self.mode = mode
        self.instance_id = f"{mode}_claude"
        self.my_status_file = WSL_STATUS_FILE if mode == "wsl" else WINDOWS_STATUS_FILE
        self.other_status_file = WINDOWS_STATUS_FILE if mode == "wsl" else WSL_STATUS_FILE

        # 初始化状态文件（如果不存在）
        self._init_status_files()

    def _init_status_files(self):
        """初始化状态文件"""
        if not self.my_status_file.exists():
            self._create_initial_status()

        # 确保共享任务文件存在
        if not SHARED_TASKS_FILE.exists():
            with open(SHARED_TASKS_FILE, 'w', encoding='utf-8') as f:
                json.dump({"tasks": [], "next_id": 1}, f, indent=2, ensure_ascii=False)

    def _create_initial_status(self):
        """创建初始状态"""
        initial_status = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "instance_id": self.instance_id,
            "current_task": "initializing_sync_manager",
            "task_status": "in_progress",
            "last_update": f"{self.instance_id}同步管理器初始化",
            "next_action": "等待对方实例响应",
            "shared_data": {
                "working_directory": str(BASE_DIR),
                "sync_directory": str(SYNC_DIR),
                "manager_version": "1.0.0"
            },
            "pending_tasks": [
                "建立初始通信",
                "确认协议版本",
                "开始测试循环"
            ],
            "cycle_count": 0
        }

        self.write_status(initial_status)

    def read_status(self, file_path: Path = None) -> Dict[str, Any]:
        """
        读取状态文件

        Args:
            file_path: 状态文件路径，None时读取对方状态

        Returns:
            状态字典
        """
        if file_path is None:
            file_path = self.other_status_file

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            print(f"读取状态文件失败 {file_path}: {e}")
            return {}

    def write_status(self, status: Dict[str, Any]) -> bool:
        """
        写入状态文件

        Args:
            status: 状态字典

        Returns:
            是否成功
        """
        try:
            # 更新时间戳
            status["timestamp"] = datetime.now(timezone.utc).isoformat()

            with open(self.my_status_file, 'w', encoding='utf-8') as f:
                json.dump(status, f, indent=2, ensure_ascii=False)

            # 记录到通信日志
            self._log_communication(f"状态更新: {status.get('current_task', 'unknown')}")
            return True
        except Exception as e:
            print(f"写入状态文件失败: {e}")
            return False

    def _log_communication(self, message: str):
        """记录通信日志"""
        try:
            with open(COMMUNICATION_LOG, 'a', encoding='utf-8') as f:
                timestamp = datetime.now(timezone.utc).isoformat()
                f.write(f"[{timestamp}] {self.instance_id}: {message}\n")
        except Exception as e:
            print(f"记录通信日志失败: {e}")

    def check_other_status(self) -> Dict[str, Any]:
        """
        检查对方状态

        Returns:
            对方状态字典
        """
        return self.read_status(self.other_status_file)

    def detect_state_change(self, previous_status: Dict[str, Any] = None) -> Dict[str, str]:
        """
        检测状态变化

        Args:
            previous_status: 之前的状态，None时从缓存读取

        Returns:
            变化检测结果
        """
        current_status = self.read_status(self.other_status_file)

        if not current_status:
            return {"error": "无法读取对方状态"}

        if previous_status is None:
            # 简单检测：返回当前状态
            return {
                "instance_id": current_status.get("instance_id", "unknown"),
                "task_status": current_status.get("task_status", "unknown"),
                "current_task": current_status.get("current_task", "unknown"),
                "has_changes": True
            }

        # 检测关键字段变化
        changes = {}
        key_fields = ["task_status", "current_task", "last_update"]

        for field in key_fields:
            old_val = previous_status.get(field)
            new_val = current_status.get(field)
            if old_val != new_val:
                changes[field] = {"old": old_val, "new": new_val}

        return {
            "instance_id": current_status.get("instance_id", "unknown"),
            "has_changes": len(changes) > 0,
            "changes": changes,
            "current_state": {
                "task_status": current_status.get("task_status"),
                "current_task": current_status.get("current_task"),
                "last_update": current_status.get("last_update")
            }
        }

    def respond_to_state(self, other_status: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据对方状态生成响应

        Args:
            other_status: 对方状态

        Returns:
            新的状态
        """
        my_current_status = self.read_status(self.my_status_file)

        if not my_current_status:
            my_current_status = self._create_initial_status_template()

        other_task_status = other_status.get("task_status", "")
        other_current_task = other_status.get("current_task", "")

        # 根据对方状态制定响应策略
        response = my_current_status.copy()

        if other_task_status == "code_modified":
            # 对方完成代码修改，需要运行测试
            response.update({
                "current_task": "running_tests",
                "task_status": "in_progress",
                "last_update": f"检测到{other_status.get('instance_id')}完成代码修改，开始运行测试",
                "next_action": "运行相关测试并收集结果"
            })

        elif other_task_status == "test_completed":
            # 对方完成测试，需要分析结果
            response.update({
                "current_task": "analyzing_test_results",
                "task_status": "in_progress",
                "last_update": f"检测到{other_status.get('instance_id')}完成测试，开始分析结果",
                "next_action": "分析log文件，找出根本原因"
            })

        elif other_task_status == "analysis_complete":
            # 对方完成分析，需要实施解决方案
            response.update({
                "current_task": "implementing_solution",
                "task_status": "in_progress",
                "last_update": f"检测到{other_status.get('instance_id')}完成分析，开始实施解决方案",
                "next_action": "基于分析结果修改代码"
            })

        else:
            # 默认响应
            response.update({
                "last_update": f"检测到{other_status.get('instance_id')}状态: {other_task_status}",
                "next_action": "继续监控状态变化"
            })

        return response

    def _create_initial_status_template(self) -> Dict[str, Any]:
        """创建初始状态模板"""
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "instance_id": self.instance_id,
            "current_task": "monitoring",
            "task_status": "pending",
            "last_update": "等待对方状态变化",
            "next_action": "监控通信状态",
            "shared_data": {},
            "pending_tasks": [],
            "cycle_count": 0
        }

    def add_shared_task(self, description: str, priority: str = "medium") -> int:
        """
        添加共享任务

        Args:
            description: 任务描述
            priority: 优先级 (high/medium/low)

        Returns:
            任务ID
        """
        try:
            with open(SHARED_TASKS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)

            task_id = data["next_id"]
            task = {
                "id": task_id,
                "description": description,
                "priority": priority,
                "status": "pending",
                "created_by": self.instance_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "assigned_to": None,
                "completed_at": None
            }

            data["tasks"].append(task)
            data["next_id"] += 1

            with open(SHARED_TASKS_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)

            self._log_communication(f"添加共享任务 #{task_id}: {description}")
            return task_id

        except Exception as e:
            print(f"添加共享任务失败: {e}")
            return -1

    def get_cycle_count(self) -> int:
        """获取当前循环计数"""
        try:
            status = self.read_status(self.my_status_file)
            return status.get("cycle_count", 0)
        except:
            return 0

    def increment_cycle_count(self) -> int:
        """增加循环计数"""
        try:
            status = self.read_status(self.my_status_file)
            current_count = status.get("cycle_count", 0)
            new_count = current_count + 1
            status["cycle_count"] = new_count
            self.write_status(status)
            return new_count
        except Exception as e:
            print(f"增加循环计数失败: {e}")
            return 0

def main():
    """主函数"""
    import argparse

    parser = argparse.ArgumentParser(description="Claude实例双向通信状态管理器")
    parser.add_argument("--mode", choices=["wsl", "windows"], default="wsl",
                       help="实例模式 (wsl 或 windows)")
    parser.add_argument("--action", choices=["check", "update", "respond", "monitor"],
                       default="check", help="执行动作")
    parser.add_argument("--task", type=str, help="添加共享任务描述")
    parser.add_argument("--priority", choices=["high", "medium", "low"],
                       default="medium", help="任务优先级")

    args = parser.parse_args()

    manager = ClaudeSyncManager(mode=args.mode)

    if args.action == "check":
        # 检查对方状态
        other_status = manager.check_other_status()
        print(f"对方状态 ({other_status.get('instance_id', 'unknown')}):")
        print(f"  任务: {other_status.get('current_task', 'unknown')}")
        print(f"  状态: {other_status.get('task_status', 'unknown')}")
        print(f"  更新: {other_status.get('last_update', 'unknown')}")
        print(f"  时间: {other_status.get('timestamp', 'unknown')}")

        # 检测变化
        changes = manager.detect_state_change()
        if changes.get("has_changes"):
            print("\n检测到状态变化:")
            for field, change in changes.get("changes", {}).items():
                print(f"  {field}: {change['old']} -> {change['new']}")

    elif args.action == "update":
        # 更新自身状态
        my_status = manager.read_status(manager.my_status_file)
        print(f"当前状态: {my_status.get('current_task', 'unknown')}")

        # 这里可以添加交互式更新逻辑
        # 暂时只记录日志
        manager._log_communication(f"手动状态更新，动作: {args.action}")
        print("状态更新记录完成")

    elif args.action == "respond":
        # 响应对方状态
        other_status = manager.check_other_status()
        if other_status:
            new_status = manager.respond_to_state(other_status)
            if manager.write_status(new_status):
                print(f"已响应对方状态: {other_status.get('task_status', 'unknown')}")
                print(f"新任务: {new_status.get('current_task')}")
                print(f"新状态: {new_status.get('task_status')}")
            else:
                print("响应失败")
        else:
            print("无法读取对方状态")

    elif args.action == "monitor":
        # 监控模式
        print(f"开始监控模式 (模式: {args.mode})")
        print("按 Ctrl+C 退出")

        previous_status = None
        try:
            while True:
                current_status = manager.check_other_status()
                changes = manager.detect_state_change(previous_status)

                if changes.get("has_changes"):
                    print(f"\n[{datetime.now(timezone.utc).isoformat()}] 检测到变化:")
                    print(f"  实例: {changes.get('instance_id')}")
                    print(f"  状态: {changes.get('current_state', {}).get('task_status')}")
                    print(f"  任务: {changes.get('current_state', {}).get('current_task')}")

                    # 自动响应
                    if current_status:
                        new_status = manager.respond_to_state(current_status)
                        manager.write_status(new_status)
                        print(f"  已自动响应: {new_status.get('current_task')}")

                previous_status = current_status
                time.sleep(10)  # 10秒检查一次

        except KeyboardInterrupt:
            print("\n监控已停止")

    if args.task:
        # 添加共享任务
        task_id = manager.add_shared_task(args.task, args.priority)
        if task_id > 0:
            print(f"共享任务添加成功: ID={task_id}")
        else:
            print("共享任务添加失败")

if __name__ == "__main__":
    main()