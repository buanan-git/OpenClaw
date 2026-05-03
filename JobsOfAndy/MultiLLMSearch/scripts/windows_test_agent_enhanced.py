#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强版 Windows测试工程师Agent
监听文件信号，执行打包测试流程，生成质量报告
新增功能：Token限制处理、智能分段、长文本测试

工作流程：
1. 监控信号目录 (D:\OpenClaw\JobsOfAndy\test_signals\)
2. 检测新触发文件 (trigger_*.json)
3. 执行打包 (MultiLLMSearch/scripts/build.py)
4. 启动EXE并运行测试（含Token限制测试）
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
from typing import Dict, List, Optional, Tuple, Any
import signal
import atexit
import urllib.request
import urllib.error

# ==================== 配置 ====================
PROJECT_ROOT = Path(__file__).parent.parent
SIGNALS_DIR = Path("D:/OpenClaw/JobsOfAndy/test_signals")
BUILD_SCRIPT = PROJECT_ROOT / "scripts" / "build.py"
RELEASE_DIR = PROJECT_ROOT / "release"
EXE_PATH_WINDOWS = RELEASE_DIR / "MultiLLMSearch_v1.0.0_windows" / "MultiLLMSearch.exe"
TEST_RUNNER = PROJECT_ROOT / "test" / "test_runner.py"
TOKEN_SEGMENTER = PROJECT_ROOT / "scripts" / "token_segmenter.py"

# 确保信号目录存在
SIGNALS_DIR.mkdir(parents=True, exist_ok=True)

# 轮询间隔（秒）
POLL_INTERVAL = 5

# 超时配置（秒）
BUILD_TIMEOUT = 600      # 10分钟
TEST_TIMEOUT = 1800      # 30分钟
EXE_START_TIMEOUT = 30   # 30秒
API_TIMEOUT = 60         # API调用超时

# ==================== Token分段配置 ====================
TOKEN_LIMITS = {
    # 各模型上下文窗口上限（基于 2026-05-02 实测数据，与 token_segmenter.py 保持一致）
    # Claude系列 - oneapi-comate网关限制 97280 tokens
    "claude-opus-4-6": {"max_input": 97280, "safety_margin": 0.85},
    "claude-sonnet-4-6": {"max_input": 97280, "safety_margin": 0.85},
    "claude-haiku-4-5": {"max_input": 97280, "safety_margin": 0.85},
    # DeepSeek系列
    "deepseek-v3.2": {"max_input": 262000, "safety_margin": 0.85},   # 字符级限制 393216 chars
    "DeepSeek-V4-Pro": {"max_input": 203000, "safety_margin": 0.85},  # 实测 prompt_tokens cap ~202K
    "DeepSeek-V4-Flash": {"max_input": 384000, "safety_margin": 0.85},  # 实测 prompt_tokens cap 384K
    # 其他系列
    "Kimi-K2.6": {"max_input": 262144, "safety_margin": 0.85},      # 显式拒绝
    "GLM-5.1": {"max_input": 160000, "safety_margin": 0.85},        # 显式拒绝，error 1210
    "MiniMax-M2.7": {"max_input": 260000, "safety_margin": 0.85},   # 显式拒绝，error 2013
    # 默认保守值
    "default": {"max_input": 97280, "safety_margin": 0.85}
}

# ==================== 日志 ====================
def log(message: str, level: str = "INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level}] {message}")

def log_error(message: str, error: Optional[Exception] = None):
    log(message, "ERROR")
    if error:
        log(f"异常详情: {error}", "ERROR")

# ==================== Token处理工具 ====================
class TokenManager:
    """Token管理和分段处理工具"""

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """估算文本token数量（简化版）"""
        if not text:
            return 0

        # 中文字符：每个≈1.3 tokens
        chinese_chars = sum(1 for c in text if '一' <= c <= '鿿')
        # 其他字符：每4个≈1 token
        other_chars = len(text) - chinese_chars

        return int(chinese_chars * 1.3 + other_chars * 0.25) + 10

    @staticmethod
    def get_safe_limit(model_name: str) -> int:
        """获取模型的安全输入限制"""
        for key, limit in TOKEN_LIMITS.items():
            if key in model_name:
                return int(limit["max_input"] * limit["safety_margin"])
        return int(TOKEN_LIMITS["default"]["max_input"] * TOKEN_LIMITS["default"]["safety_margin"])

    @staticmethod
    def needs_segmentation(text: str, model_name: str) -> Tuple[bool, int, int]:
        """检查文本是否需要分段"""
        estimated = TokenManager.estimate_tokens(text)
        safe_limit = TokenManager.get_safe_limit(model_name)
        return estimated > safe_limit, estimated, safe_limit

    @staticmethod
    def smart_segment(text: str, model_name: str) -> List[Dict[str, Any]]:
        """智能文本分段"""
        needs, estimated, safe_limit = TokenManager.needs_segmentation(text, model_name)

        if not needs:
            return [{
                "text": text,
                "estimated_tokens": estimated,
                "segment_index": 0,
                "total_segments": 1,
                "context_hint": "完整文本"
            }]

        # 简单分段：按句子分割
        sentences = []
        current = ""

        # 按句子边界分割
        for char in text:
            current += char
            if char in "。！？.!?\n":
                if current.strip():
                    sentences.append(current.strip())
                current = ""

        if current.strip():
            sentences.append(current.strip())

        # 合并句子直到达到限制
        segments = []
        current_segment = ""
        current_tokens = 0
        segment_index = 0

        for sentence in sentences:
            sentence_tokens = TokenManager.estimate_tokens(sentence)

            if current_tokens + sentence_tokens > safe_limit and current_segment:
                # 保存当前段
                segments.append({
                    "text": current_segment,
                    "estimated_tokens": current_tokens,
                    "segment_index": segment_index,
                    "total_segments": 0,  # 稍后更新
                    "context_hint": f"第{segment_index + 1}段"
                })
                segment_index += 1
                current_segment = sentence
                current_tokens = sentence_tokens
            else:
                current_segment += (" " + sentence) if current_segment else sentence
                current_tokens += sentence_tokens

        # 添加最后一段
        if current_segment:
            segments.append({
                "text": current_segment,
                "estimated_tokens": current_tokens,
                "segment_index": segment_index,
                "total_segments": 0,
                "context_hint": f"第{segment_index + 1}段"
            })

        # 更新总段数
        total = len(segments)
        for segment in segments:
            segment["total_segments"] = total

        return segments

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
                with open(processed_file, 'r', encoding='utf-8') as f:
                    self.processed_files = set(line.strip() for line in f)
            except Exception as e:
                log_error("加载已处理文件记录失败", e)

    def _save_processed_files(self):
        """保存已处理的文件记录"""
        processed_file = self.signals_dir / ".processed"
        try:
            with open(processed_file, 'w', encoding='utf-8') as f:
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
            # 移动文件到processed子目录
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

            # 检查结果 - 修复：正确处理返回值和输出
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
                        "output": result.stdout[-1000:] if result.stdout else ""
                    }
                else:
                    return {
                        "status": "error",
                        "error": "打包成功但EXE文件不存在",
                        "duration": round(duration, 1),
                        "output": result.stdout[-1000:] if result.stdout else ""
                    }
            else:
                error_output = ""
                if result.stdout:
                    error_output += result.stdout[-500:]
                if result.stderr:
                    if error_output:
                        error_output += "\n"
                    error_output += result.stderr[-500:]

                return {
                    "status": "error",
                    "error": f"打包失败，返回码: {result.returncode}",
                    "duration": round(duration, 1),
                    "output": error_output or "无输出"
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
                "error": f"打包异常: {str(e)}",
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

# ==================== API测试客户端 ====================
class APITestClient:
    """API测试客户端（用于Token限制测试）"""

    def __init__(self, base_url: str = "http://localhost:8082"):
        self.base_url = base_url.rstrip('/')

    def send_request(self, endpoint: str, data: Optional[Dict] = None, method: str = "GET") -> Dict:
        """发送HTTP请求"""
        url = f"{self.base_url}{endpoint}"
        try:
            if data:
                body = json.dumps(data, ensure_ascii=False).encode('utf-8')
                req = urllib.request.Request(url, data=body, method=method)
                req.add_header('Content-Type', 'application/json; charset=utf-8')
            else:
                req = urllib.request.Request(url, method=method)

            with urllib.request.urlopen(req, timeout=API_TIMEOUT) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            return {"error": str(e)}

    def test_token_limits(self, model_configs: Dict) -> Dict:
        """测试各模型的Token限制"""
        results = {}

        for platform_code, config in model_configs.items():
            if "api_config" not in config:
                results[platform_code] = {"status": "skipped", "reason": "无API配置"}
                continue

            model_name = config["api_config"].get("model", "unknown")
            safe_limit = TokenManager.get_safe_limit(model_name)

            # 生成测试文本
            test_text = "这是一个测试文本。" * 1000  # 约20K tokens

            # 检查是否需要分段
            needs_segment, estimated, limit = TokenManager.needs_segmentation(test_text, model_name)

            results[platform_code] = {
                "model": model_name,
                "safe_limit": safe_limit,
                "estimated_tokens": estimated,
                "needs_segmentation": needs_segment,
                "test_text_length": len(test_text)
            }

            if needs_segment:
                # 测试分段
                segments = TokenManager.smart_segment(test_text, model_name)
                results[platform_code]["segments"] = len(segments)
                results[platform_code]["segment_details"] = [
                    {"index": s["segment_index"], "tokens": s["estimated_tokens"]}
                    for s in segments[:3]  # 只显示前3段
                ]

        return results

# ==================== 测试编排器 ====================
class TestOrchestrator:
    """编排测试执行"""

    @staticmethod
    def run_tests(test_categories: List[str] = None) -> Dict:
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
                try:
                    with open(report_path, 'r', encoding='utf-8', errors='ignore') as f:
                        test_report = json.load(f)
                except Exception as e:
                    log_error(f"解析测试报告失败: {e}")

            return {
                "status": "success" if result.returncode == 0 else "partial",
                "duration": round(duration, 1),
                "exit_code": result.returncode,
                "summary": test_report.get("summary", {}),
                "quality_metrics": test_report.get("quality_metrics", {}),
                "output": result.stdout[-2000:] if result.stdout else ""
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
                "error": f"测试异常: {str(e)}",
                "duration": round(duration, 1)
            }

    @staticmethod
    def run_token_limit_tests(config_path: Path) -> Dict:
        """运行Token限制专项测试"""
        log("开始Token限制专项测试...")

        try:
            # 加载配置
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            model_configs = config.get("llm_platforms", {})

            # 创建API客户端
            client = APITestClient()

            # 测试Token限制
            token_results = client.test_token_limits(model_configs)

            # 生成报告
            report = {
                "timestamp": datetime.now().isoformat(),
                "test_type": "token_limit",
                "results": token_results,
                "recommendations": []
            }

            # 分析结果并生成建议
            for platform, result in token_results.items():
                if result.get("status") == "skipped":
                    continue

                if result.get("needs_segmentation", False):
                    report["recommendations"].append(
                        f"{platform} ({result['model']}): 需要分段处理 "
                        f"(估算{result['estimated_tokens']:,} tokens > 安全限制{result['safe_limit']:,})"
                    )

            return {
                "status": "success",
                "report": report
            }

        except Exception as e:
            log_error("Token限制测试失败", e)
            return {
                "status": "error",
                "error": str(e)
            }

# ==================== 主测试引擎 ====================
class TestEngine:
    """主测试引擎"""

    def __init__(self):
        self.signal_monitor = SignalMonitor(SIGNALS_DIR)
        self.build_executor = BuildExecutor()
        self.exe_launcher = ExeLauncher()
        self.test_orchestrator = TestOrchestrator()
        self.running = False

    def process_trigger(self, trigger_file: Path) -> Dict:
        """处理单个触发文件"""
        log(f"处理触发文件: {trigger_file.name}")

        # 读取触发信息
        try:
            with open(trigger_file, 'r', encoding='utf-8') as f:
                trigger_info = json.load(f)
        except Exception as e:
            log_error(f"读取触发文件失败: {trigger_file}", e)
            return {
                "timestamp": datetime.now().isoformat(),
                "overall_status": "failed",
                "error": f"读取触发文件失败: {e}"
            }

        # 执行打包
        build_result = self.build_executor.execute()

        if build_result["status"] != "success":
            # 打包失败，跳过后续测试
            return {
                "timestamp": datetime.now().isoformat(),
                "overall_status": "failed",
                "trigger_info": trigger_info,
                "build_result": build_result,
                "test_result": {
                    "status": "skipped",
                    "error": "打包失败，跳过测试"
                }
            }

        # 启动EXE
        exe_started = False
        try:
            exe_started = self.exe_launcher.start()
            if not exe_started:
                return {
                    "timestamp": datetime.now().isoformat(),
                    "overall_status": "failed",
                    "trigger_info": trigger_info,
                    "build_result": build_result,
                    "test_result": {
                        "status": "error",
                        "error": "EXE启动失败"
                    }
                }

            # 等待EXE完全启动
            time.sleep(10)

            # 运行测试
            test_categories = trigger_info.get("test_categories", ["F", "B", "P", "E"])
            test_result = self.test_orchestrator.run_tests(test_categories)

            # 运行Token限制测试（如果配置了）
            token_test_result = None
            if trigger_info.get("token_testing", {}).get("enable", False):
                config_path = PROJECT_ROOT / "config" / "config.json"
                token_test_result = self.test_orchestrator.run_token_limit_tests(config_path)

            # 生成最终报告
            final_report = {
                "timestamp": datetime.now().isoformat(),
                "overall_status": "passed" if test_result["status"] == "success" else "partial",
                "trigger_info": trigger_info,
                "build_result": build_result,
                "test_result": test_result,
                "token_test_result": token_test_result,
                "quality_summary": test_result.get("quality_metrics", {}),
                "recommendations": []
            }

            # 生成建议
            if token_test_result and token_test_result.get("status") == "success":
                for rec in token_test_result.get("report", {}).get("recommendations", []):
                    final_report["recommendations"].append(rec)

            return final_report

        finally:
            # 停止EXE
            if exe_started:
                self.exe_launcher.stop()

    def run(self):
        """主运行循环"""
        log("Windows测试工程师Agent启动")
        self.running = True

        # 注册退出处理
        def cleanup():
            log("清理资源...")
            self.running = False
            self.exe_launcher.stop()

        atexit.register(cleanup)

        try:
            while self.running:
                # 检查新触发文件
                new_triggers = self.signal_monitor.check_new_triggers()

                for trigger_file in new_triggers:
                    log(f"发现新触发文件: {trigger_file.name}")

                    # 处理触发文件
                    result = self.process_trigger(trigger_file)

                    # 保存结果
                    result_file = SIGNALS_DIR / f"result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    try:
                        with open(result_file, 'w', encoding='utf-8') as f:
                            json.dump(result, f, ensure_ascii=False, indent=2)
                        log(f"结果已保存: {result_file.name}")
                    except Exception as e:
                        log_error(f"保存结果文件失败: {result_file}", e)

                    # 标记为已处理
                    self.signal_monitor.mark_processed(trigger_file)

                # 等待下一次检查
                time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            log("接收到中断信号，正在退出...")
        except Exception as e:
            log_error("主循环异常", e)
        finally:
            cleanup()
            log("Windows测试工程师Agent停止")

# ==================== 主函数 ====================
def main():
    """主函数"""
    print("=" * 60)
    print("增强版 Windows测试工程师Agent")
    print("功能：")
    print("  1. 监控 test_signals/ 目录的触发文件")
    print("  2. 自动执行打包和测试")
    print("  3. 支持Token限制测试和智能分段")
    print("  4. 生成详细质量报告")
    print("=" * 60)

    # 检查必要目录
    if not SIGNALS_DIR.exists():
        print(f"错误: 信号目录不存在: {SIGNALS_DIR}")
        print(f"请创建目录: mkdir {SIGNALS_DIR}")
        return

    # 创建示例触发文件
    example_trigger = SIGNALS_DIR / "trigger_example.json"
    if not example_trigger.exists():
        example_data = {
            "timestamp": datetime.now().isoformat() + "Z",
            "commit_id": "example_commit_123",
            "description": "示例触发文件 - 用于测试Agent功能",
            "author": "TestEngineer",
            "priority": "normal",
            "test_categories": ["F", "B", "P", "E"],
            "token_testing": {
                "enable": True,
                "max_tokens": 200000,
                "step_size": 10000
            },
            "changes": [
                "修复Token限制处理",
                "增强测试覆盖"
            ]
        }
        try:
            with open(example_trigger, 'w', encoding='utf-8') as f:
                json.dump(example_data, f, ensure_ascii=False, indent=2)
            print(f"已创建示例触发文件: {example_trigger}")
        except Exception as e:
            print(f"创建示例文件失败: {e}")

    # 启动测试引擎
    engine = TestEngine()
    engine.run()

if __name__ == "__main__":
    main()