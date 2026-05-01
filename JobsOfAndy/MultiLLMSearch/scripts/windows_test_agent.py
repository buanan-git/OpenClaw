#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Windows测试工程师Agent
监听文件信号，执行打包测试流程，生成质量报告

工作流程：
1. 监控信号目录 (D:\OpenClaw\JobsOfAndy\test_signals\)
2. 检测新触发文件 (trigger_*.json)
3. 执行打包 (MultiLLMSearch/scripts/build.py)
4. 启动EXE并运行测试
5. 生成结果文件 (result_*.json)
6. 等待下一轮触发

通信协议：
- 触发文件: trigger_{timestamp}.json
- 结果文件: result_{timestamp}.json
- 轮询间隔: 5秒
"""

import os
import sys
import json
import time
import shutil
import threading
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import signal
import atexit

# ==================== 配置 ====================
PROJECT_ROOT = Path(__file__).parent.parent
SIGNALS_DIR = Path("D:/OpenClaw/JobsOfAndy/test_signals")
BUILD_SCRIPT = PROJECT_ROOT / "scripts" / "build.py"
RELEASE_DIR = PROJECT_ROOT / "release"
EXE_PATH_WINDOWS = RELEASE_DIR / "MultiLLMSearch_v1.0.0_windows" / "MultiLLMSearch.exe"
TEST_RUNNER = PROJECT_ROOT / "test" / "test_runner.py"

# 确保信号目录存在
SIGNALS_DIR.mkdir(parents=True, exist_ok=True)

# 轮询间隔（秒）
POLL_INTERVAL = 5

# 超时配置（秒）
BUILD_TIMEOUT = 600      # 10分钟
TEST_TIMEOUT = 1800      # 30分钟
EXE_START_TIMEOUT = 30   # 30秒

# ==================== 日志 ====================
def log(message: str, level: str = "INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level}] {message}")

def log_error(message: str, error: Optional[Exception] = None):
    log(message, "ERROR")
    if error:
        log(f"异常详情: {error}", "ERROR")

# ==================== 信号监控 ====================
class SignalMonitor:
    """监控信号目录的新触发文件"""

    def __init__(self, signals_dir: Path):
        self.signals_dir = signals_dir
        self.processed_files = set()
        self._load_processed_files()

    def _load_processed_files(self):
        """加载已处理的文件记录"""
        processed_file = self.signals_dir / ".processed"
        if processed_file.exists():
            try:
                with open(processed_file, 'r') as f:
                    self.processed_files = set(line.strip() for line in f)
            except Exception as e:
                log_error("加载已处理文件记录失败", e)

    def _save_processed_files(self):
        """保存已处理的文件记录"""
        processed_file = self.signals_dir / ".processed"
        try:
            with open(processed_file, 'w') as f:
                for file in self.processed_files:
                    f.write(file + "\n")
        except Exception as e:
            log_error("保存已处理文件记录失败", e)

    def check_new_triggers(self) -> List[Path]:
        """检查新的触发文件"""
        new_files = []
        try:
            for file in self.signals_dir.glob("trigger_*.json"):
                if file.name not in self.processed_files:
                    new_files.append(file)
        except Exception as e:
            log_error("检查触发文件失败", e)
        return new_files

    def mark_processed(self, file: Path):
        """标记文件为已处理"""
        self.processed_files.add(file.name)
        self._save_processed_files()
        try:
            # 可选：移动文件到processed子目录
            processed_dir = self.signals_dir / "processed"
            processed_dir.mkdir(exist_ok=True)
            shutil.move(str(file), str(processed_dir / file.name))
        except Exception as e:
            log_error(f"移动文件 {file} 失败", e)

# ==================== 打包执行器 ====================
class BuildExecutor:
    """执行打包脚本并验证结果"""

    @staticmethod
    def execute() -> Dict:
        """执行打包流程"""
        log("开始执行打包...")
        start_time = time.time()

        if not BUILD_SCRIPT.exists():
            return {"status": "error", "error": f"打包脚本不存在: {BUILD_SCRIPT}"}

        try:
            # 切换到项目根目录
            original_cwd = os.getcwd()
            os.chdir(PROJECT_ROOT)

            # 执行打包命令
            cmd = [sys.executable, str(BUILD_SCRIPT), "--skip-mac-export"]
            log(f"执行命令: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=BUILD_TIMEOUT,
                encoding='utf-8', errors='ignore'
            )

            duration = time.time() - start_time
            os.chdir(original_cwd)

            # 检查结果
            success = result.returncode == 0
            if success:
                # 验证打包输出
                if EXE_PATH_WINDOWS.exists():
                    log(f"打包成功，耗时: {duration:.1f}秒")
                    return {
                        "status": "success",
                        "duration": round(duration, 1),
                        "artifacts": {
                            "exe": str(EXE_PATH_WINDOWS),
                            "zip": str(RELEASE_DIR / "MultiLLMSearch_v1.0.0_windows.zip")
                        },
                        "output": result.stdout[-1000:]  # 最后1000字符
                    }
                else:
                    return {
                        "status": "error",
                        "error": "打包成功但EXE文件不存在",
                        "duration": round(duration, 1),
                        "output": result.stdout[-1000:]
                    }
            else:
                return {
                    "status": "error",
                    "error": f"打包失败，返回码: {result.returncode}",
                    "duration": round(duration, 1),
                    "output": result.stdout[-1000:] + "\n" + result.stderr[-1000:]
                }

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            return {
                "status": "error",
                "error": f"打包超时 ({BUILD_TIMEOUT}秒)",
                "duration": round(duration, 1)
            }
        except Exception as e:
            duration = time.time() - start_time
            return {
                "status": "error",
                "error": f"打包异常: {e}",
                "duration": round(duration, 1)
            }

# ==================== EXE启动器 ====================
class ExeLauncher:
    """启动打包好的EXE并进行健康检查"""

    def __init__(self):
        self.process = None

    def start(self) -> bool:
        """启动EXE"""
        if not EXE_PATH_WINDOWS.exists():
            log(f"EXE文件不存在: {EXE_PATH_WINDOWS}", "ERROR")
            return False

        try:
            log(f"启动EXE: {EXE_PATH_WINDOWS}")
            # 使用subprocess.Popen启动，不等待
            self.process = subprocess.Popen(
                [str(EXE_PATH_WINDOWS)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8', errors='ignore'
            )

            # 等待启动
            time.sleep(5)

            # 简单健康检查：检查进程是否运行
            if self.process.poll() is not None:
                log("EXE进程已退出", "ERROR")
                return False

            log("EXE启动成功")
            return True

        except Exception as e:
            log_error("启动EXE失败", e)
            return False

    def stop(self):
        """停止EXE进程"""
        if self.process:
            log("停止EXE进程")
            try:
                self.process.terminate()
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
            except Exception as e:
                log_error("停止EXE进程失败", e)
            finally:
                self.process = None

# ==================== 测试编排器 ====================
class TestOrchestrator:
    """编排测试执行"""

    @staticmethod
    def run_tests() -> Dict:
        """运行测试套件"""
        log("开始执行测试套件...")
        start_time = time.time()

        if not TEST_RUNNER.exists():
            return {"status": "error", "error": f"测试运行器不存在: {TEST_RUNNER}"}

        try:
            cmd = [sys.executable, str(TEST_RUNNER)]
            log(f"执行测试命令: {' '.join(cmd)}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=TEST_TIMEOUT,
                encoding='utf-8', errors='ignore'
            )

            duration = time.time() - start_time

            # 解析测试报告
            report_path = PROJECT_ROOT / "docs" / "test_report.json"
            test_report = {}
            if report_path.exists():
                with open(report_path, 'r', encoding='utf-8', errors='ignore') as f:
                    test_report = json.load(f)

            return {
                "status": "success" if result.returncode == 0 else "partial",
                "duration": round(duration, 1),
                "exit_code": result.returncode,
                "summary": test_report.get("summary", {}),
                "quality_metrics": test_report.get("quality_metrics", {}),
                "output": result.stdout[-2000:]  # 最后2000字符
            }

        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            return {
                "status": "error",
                "error": f"测试超时 ({TEST_TIMEOUT}秒)",
                "duration": round(duration, 1)
            }
        except Exception as e:
            duration = time.time() - start_time
            return {
                "status": "error",
                "error": f"测试异常: {e}",
                "duration": round(duration, 1)
            }

# ==================== 报告生成器 ====================
class ReportGenerator:
    """生成测试结果报告"""

    @staticmethod
    def generate(trigger_info: Dict, build_result: Dict, test_result: Dict) -> Dict:
        """生成完整测试报告"""
        timestamp = datetime.now().isoformat()

        # 计算总体状态
        build_ok = build_result.get("status") == "success"
        test_ok = test_result.get("status") in ["success", "partial"]
        overall_status = "success" if build_ok and test_ok else "failed"

        # 提取关键指标
        quality_metrics = test_result.get("quality_metrics", {})

        report = {
            "timestamp": timestamp,
            "overall_status": overall_status,
            "trigger_info": trigger_info,
            "build_result": build_result,
            "test_result": test_result,
            "quality_summary": {
                "functionality_rate": quality_metrics.get("functionality", {}).get("rate", 0),
                "availability_rate": quality_metrics.get("availability", {}).get("rate", 0),
                "avg_response_time": quality_metrics.get("performance", {}).get("avg_response_time", 0),
                "p95_response_time": quality_metrics.get("performance", {}).get("p95_response_time", 0)
            },
            "recommendations": ReportGenerator._generate_recommendations(build_result, test_result)
        }

        return report

    @staticmethod
    def _generate_recommendations(build_result: Dict, test_result: Dict) -> List[str]:
        """生成优化建议"""
        recommendations = []

        # 打包相关建议
        if build_result.get("status") != "success":
            recommendations.append("检查打包脚本依赖和环境配置")

        # 测试相关建议
        test_summary = test_result.get("summary", {})
        if test_summary.get("success_rate", 100) < 95:
            recommendations.append("优化失败测试用例，检查平台稳定性")

        # 性能建议
        quality_metrics = test_result.get("quality_metrics", {})
        p95 = quality_metrics.get("performance", {}).get("p95_response_time", 0)
        if p95 > 60:
            recommendations.append(f"优化响应时间 (当前P95: {p95}s，目标<60s)")

        if not recommendations:
            recommendations.append("所有质量指标达标，保持当前状态")

        return recommendations

# ==================== 主工作流 ====================
class WindowsTestAgent:
    """Windows测试工程师Agent主类"""

    def __init__(self):
        self.signal_monitor = SignalMonitor(SIGNALS_DIR)
        self.exe_launcher = ExeLauncher()
        self.running = True

        # 注册退出处理
        atexit.register(self.cleanup)
        signal.signal(signal.SIGINT, self.handle_signal)
        signal.signal(signal.SIGTERM, self.handle_signal)

    def handle_signal(self, signum, frame):
        """处理退出信号"""
        log(f"收到退出信号 {signum}，正在关闭...")
        self.running = False

    def cleanup(self):
        """清理资源"""
        log("执行清理...")
        self.exe_launcher.stop()

    def process_trigger_file(self, trigger_file: Path):
        """处理单个触发文件"""
        log(f"处理触发文件: {trigger_file}")

        # 1. 读取触发信息
        trigger_info = self._read_trigger_file(trigger_file)
        if not trigger_info:
            log(f"无法读取触发文件: {trigger_file}", "ERROR")
            return

        # 2. 执行打包
        build_executor = BuildExecutor()
        build_result = build_executor.execute()

        # 3. 如果打包成功，启动EXE并运行测试
        test_result = {"status": "skipped", "error": "打包失败，跳过测试"}
        if build_result.get("status") == "success":
            # 启动EXE
            if self.exe_launcher.start():
                try:
                    # 运行测试
                    test_result = TestOrchestrator.run_tests()
                finally:
                    # 停止EXE
                    self.exe_launcher.stop()
            else:
                test_result = {"status": "error", "error": "EXE启动失败"}

        # 4. 生成报告
        report = ReportGenerator.generate(trigger_info, build_result, test_result)

        # 5. 保存结果文件
        self._save_result_file(trigger_file, report)

        # 6. 标记触发文件为已处理
        self.signal_monitor.mark_processed(trigger_file)

        log(f"处理完成: {trigger_file}")

    def _read_trigger_file(self, trigger_file: Path) -> Optional[Dict]:
        """读取触发文件内容"""
        try:
            with open(trigger_file, 'r', encoding='utf-8', errors='ignore') as f:
                content = json.load(f)

            # 确保包含必要字段
            if "timestamp" not in content:
                content["timestamp"] = datetime.now().isoformat()

            return content
        except Exception as e:
            log_error(f"读取触发文件失败: {trigger_file}", e)
            return None

    def _save_result_file(self, trigger_file: Path, report: Dict):
        """保存结果文件"""
        try:
            # 生成结果文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            result_filename = f"result_{timestamp}.json"
            result_file = SIGNALS_DIR / result_filename

            with open(result_file, 'w', encoding='utf-8', errors='ignore') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)

            log(f"结果文件已保存: {result_file}")
        except Exception as e:
            log_error("保存结果文件失败", e)

    def run(self):
        """主运行循环"""
        log("Windows测试工程师Agent启动")
        log(f"监控目录: {SIGNALS_DIR}")
        log(f"项目根目录: {PROJECT_ROOT}")
        log(f"轮询间隔: {POLL_INTERVAL}秒")
        log("等待触发文件... (按Ctrl+C退出)")

        while self.running:
            try:
                # 检查新触发文件
                new_triggers = self.signal_monitor.check_new_triggers()

                if new_triggers:
                    log(f"发现 {len(new_triggers)} 个新触发文件")
                    for trigger_file in new_triggers:
                        self.process_trigger_file(trigger_file)
                else:
                    # 无新文件，等待
                    time.sleep(POLL_INTERVAL)

            except KeyboardInterrupt:
                log("收到键盘中断，正在退出...")
                self.running = False
            except Exception as e:
                log_error("主循环异常", e)
                time.sleep(POLL_INTERVAL)  # 避免疯狂循环

        log("Windows测试工程师Agent停止")

# ==================== 主函数 ====================
def main():
    """主入口点"""
    agent = WindowsTestAgent()
    agent.run()

if __name__ == "__main__":
    main()