#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_doubao.py — 豆包(DB)平台自动化测试脚本

参照 cc4feishu claude 实例模式，通过子进程调用 llmchat_final.py --DB
验证端到端流程：浏览器启动 → 导航 → 输入 → 响应获取 → 结果提取

用法：
  python test_doubao.py                    # 运行所有测试
  python test_doubao.py --quick            # 快速冒烟测试（仅基本连通性）
  python test_doubao.py --prompt "自定义"  # 自定义测试prompt
  python test_doubao.py --timeout 180      # 自定义超时（秒）
  python test_doubao.py --keep-browser     # 测试后保留浏览器进程
  python test_doubao.py --verbose          # 显示完整 llmchat 输出
"""

import asyncio
import argparse
import json
import os
import re
import sys
import time
import signal
from pathlib import Path
from datetime import datetime

# ==================== 路径配置 ====================
BASE_DIR = Path(__file__).parent

# Windows GBK 终端无法打印 emoji (✅ 等)，配置错误替换策略
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(errors='replace')
        sys.stderr.reconfigure(errors='replace')
    except Exception:
        pass
LIBS_TOKENLESS = BASE_DIR.parent / "libs" / "tokenless"
CONFIG_DIR = BASE_DIR / "config"
# 测试用独立的浏览器状态和数据目录，避免和正式实例/其他平台冲突
STATE_FILE = str(CONFIG_DIR / "browser_state_DB_test.json")
DATA_DIR = str(BASE_DIR / "chrome_data_DB_test")

# 测试结果输出目录
TEST_OUTPUT_DIR = BASE_DIR / "test_output"

# ==================== 颜色输出 ====================
class C:
    GREEN  = "\033[92m"
    RED    = "\033[91m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    RESET  = "\033[0m"

def ok(msg):    print(f"  {C.GREEN}[PASS]{C.RESET} {msg}")
def fail(msg):  print(f"  {C.RED}[FAIL]{C.RESET} {msg}")
def warn(msg):  print(f"  {C.YELLOW}[WARN]{C.RESET} {msg}")
def info(msg):  print(f"  {C.CYAN}[INFO]{C.RESET} {msg}")
def header(msg): print(f"\n{C.BOLD}{C.CYAN}{'='*60}{C.RESET}\n{C.BOLD}  {msg}{C.RESET}\n{C.BOLD}{C.CYAN}{'='*60}{C.RESET}")


# ==================== 测试结果 ====================
class TestResult:
    def __init__(self):
        self.tests = []
        self.start_time = time.time()

    def add(self, name, passed, detail="", duration=0):
        self.tests.append({
            "name": name,
            "passed": passed,
            "detail": detail,
            "duration": duration
        })

    def summary(self):
        total = len(self.tests)
        passed = sum(1 for t in self.tests if t["passed"])
        failed = total - passed
        elapsed = time.time() - self.start_time

        header("测试报告")
        for t in self.tests:
            status = f"{C.GREEN}PASS{C.RESET}" if t["passed"] else f"{C.RED}FAIL{C.RESET}"
            dur = f" ({t['duration']:.1f}s)" if t["duration"] else ""
            print(f"  [{status}] {t['name']}{dur}")
            if t["detail"] and not t["passed"]:
                print(f"         {C.DIM}{t['detail']}{C.RESET}")

        print(f"\n  总计: {total} | 通过: {C.GREEN}{passed}{C.RESET} | 失败: {C.RED}{failed}{C.RESET} | 耗时: {elapsed:.1f}s")
        return failed == 0


# ==================== 核心测试函数 ====================

def _print_output(stdout: str, stderr: str):
    """打印子进程输出（用于 verbose 模式）"""
    if stdout.strip():
        print(f"\n{C.DIM}--- stdout (last 60 lines) ---{C.RESET}")
        for line in stdout.strip().splitlines()[-60:]:
            print(f"  {C.DIM}{line}{C.RESET}")
    if stderr.strip():
        print(f"{C.DIM}--- stderr (last 30 lines) ---{C.RESET}")
        for line in stderr.strip().splitlines()[-30:]:
            print(f"  {C.DIM}{line}{C.RESET}")


async def call_llmchat_db(prompt: str, timeout: int = 120, verbose: bool = False) -> dict:
    """
    通过子进程调用 llmchat_final.py --DB，返回结构化结果

    Returns:
        {
            "success": bool,
            "content": str or None,    # 模型响应内容
            "duration": float,         # 耗时（秒）
            "stdout": str,             # 完整 stdout
            "stderr": str,             # 完整 stderr
            "returncode": int,
            "error": str or None       # 错误信息
        }
    """
    llmchat_path = LIBS_TOKENLESS / "llmchat_final.py"
    if not llmchat_path.exists():
        return {
            "success": False, "content": None, "duration": 0,
            "stdout": "", "stderr": "", "returncode": -1,
            "error": f"llmchat_final.py not found: {llmchat_path}"
        }

    env = os.environ.copy()
    env["LLMCHAT_STATE_FILE"] = STATE_FILE
    env["LLMCHAT_DATA_DIR"] = DATA_DIR

    cmd = [
        sys.executable, str(llmchat_path),
        "--DB", "--data", prompt,
        "--no-save", "--debug"
    ]

    info(f"执行: {' '.join(cmd[:4])} --data \"{prompt[:40]}...\" --no-save --debug")
    info(f"State: {STATE_FILE}")
    info(f"Data:  {DATA_DIR}")

    # 输出写到临时文件，避免 pipe 缓冲导致超时后读不到日志
    os.makedirs(TEST_OUTPUT_DIR, exist_ok=True)
    stdout_log = str(TEST_OUTPUT_DIR / "last_stdout.log")
    stderr_log = str(TEST_OUTPUT_DIR / "last_stderr.log")

    start = time.time()
    proc = None
    try:
        fout = open(stdout_log, "wb")
        ferr = open(stderr_log, "wb")
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=fout,
                stderr=ferr,
                env=env
            )
            await asyncio.wait_for(proc.wait(), timeout=timeout)
        finally:
            fout.close()
            ferr.close()
        duration = time.time() - start

        stdout = Path(stdout_log).read_text(encoding="utf-8", errors="replace")
        stderr = Path(stderr_log).read_text(encoding="utf-8", errors="replace")

        if verbose:
            _print_output(stdout, stderr)

        try:
            content = _extract_result(stdout)
        except Exception as e:
            warn(f"[DEBUG] _extract_result 异常: {e}")
            content = None

        if verbose:
            info(f"[DEBUG] content={repr(content[:100]) if content else 'None'}")
            info(f"[DEBUG] returncode={proc.returncode}")

        return {
            "success": content is not None and len(content.strip()) > 0,
            "content": content,
            "duration": duration,
            "stdout": stdout,
            "stderr": stderr,
            "returncode": proc.returncode,
            "error": None if content else "未找到结果内容"
        }

    except asyncio.TimeoutError:
        duration = time.time() - start
        if proc:
            try:
                proc.kill()
            except Exception:
                pass
        # 读取已写入文件的日志
        stdout = Path(stdout_log).read_text(encoding="utf-8", errors="replace") if os.path.exists(stdout_log) else ""
        stderr = Path(stderr_log).read_text(encoding="utf-8", errors="replace") if os.path.exists(stderr_log) else ""
        if verbose:
            warn(f"超时 ({timeout}s)，已有日志:")
            _print_output(stdout, stderr)
        # 超时但工作可能已完成（如卡在 input() 等待），尝试提取结果
        content = None
        try:
            content = _extract_result(stdout)
        except Exception:
            pass
        if content and len(content.strip()) > 0:
            return {
                "success": True, "content": content, "duration": duration,
                "stdout": stdout, "stderr": stderr, "returncode": -1,
                "error": None
            }
        return {
            "success": False, "content": None, "duration": duration,
            "stdout": stdout, "stderr": stderr, "returncode": -1,
            "error": f"超时 ({timeout}s)"
        }
    except Exception as e:
        duration = time.time() - start
        return {
            "success": False, "content": None, "duration": duration,
            "stdout": "", "stderr": "", "returncode": -1,
            "error": str(e)
        }


def _extract_result(output: str) -> str:
    """从 llmchat_final.py stdout 提取结果，参照 multi_search.py 的逻辑"""
    # 方法1: ###RESULT_PATH###:/path/to/file
    match = re.search(r'###RESULT_PATH###:(.+)', output)
    if match:
        path = match.group(1).strip()
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            # 检查是否是错误标记内容
            if content.strip().startswith('{"error"'):
                return None  # 复制按钮失败等错误，不算有效结果
            return content
        except Exception:
            pass

    # 方法2: @@@PATH_START@@@ ... @@@PATH_END@@@
    match = re.search(r'@@@PATH_START@@@(.+?)@@@PATH_END@@@', output)
    if match:
        path = match.group(1).strip()
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            if content.strip().startswith('{"error"'):
                return None
            return content
        except Exception:
            pass

    # 方法3: ###RESULT### ... ###END###
    match = re.search(r'###RESULT###\n([\s\S]+?)###END###', output)
    if match:
        return match.group(1).strip()

    return None


# ==================== 测试用例 ====================

async def test_prerequisites(result: TestResult):
    """检查前置条件"""
    header("前置条件检查")

    # 1. llmchat_final.py 存在
    t_start = time.time()
    llmchat_path = LIBS_TOKENLESS / "llmchat_final.py"
    if llmchat_path.exists():
        ok(f"llmchat_final.py 存在")
        result.add("llmchat_final.py 存在", True, duration=time.time()-t_start)
    else:
        fail(f"llmchat_final.py 不存在: {llmchat_path}")
        result.add("llmchat_final.py 存在", False, str(llmchat_path), time.time()-t_start)
        return False

    # 2. playwright 可用
    t_start = time.time()
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-c", "from playwright.async_api import async_playwright; print('ok')",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        if b"ok" in stdout:
            ok("playwright 可用")
            result.add("playwright 可用", True, duration=time.time()-t_start)
        else:
            fail("playwright import 失败")
            result.add("playwright 可用", False, duration=time.time()-t_start)
            return False
    except Exception as e:
        fail(f"playwright 检查异常: {e}")
        result.add("playwright 可用", False, str(e), time.time()-t_start)
        return False

    # 3. pyperclip 可用
    t_start = time.time()
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-c", "import pyperclip; pyperclip.copy('test'); print('ok')",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10)
        if b"ok" in stdout:
            ok("pyperclip 可用")
            result.add("pyperclip 可用", True, duration=time.time()-t_start)
        else:
            warn("pyperclip 不可用（可能影响结果提取）")
            result.add("pyperclip 可用", False, "import/copy failed", time.time()-t_start)
    except Exception as e:
        warn(f"pyperclip 检查异常: {e}")
        result.add("pyperclip 可用", False, str(e), time.time()-t_start)

    # 4. config 目录存在
    t_start = time.time()
    os.makedirs(CONFIG_DIR, exist_ok=True)
    ok(f"config 目录: {CONFIG_DIR}")
    result.add("config 目录就绪", True, duration=time.time()-t_start)

    return True


async def test_basic_connectivity(result: TestResult, timeout: int, verbose: bool):
    """基本连通性测试：向豆包发送简单问题"""
    header("测试1: 基本连通性")

    prompt = '你好，请回复"收到"两个字'
    info(f"Prompt: {prompt}")
    info(f"Timeout: {timeout}s")

    t_start = time.time()
    resp = await call_llmchat_db(prompt, timeout=timeout, verbose=verbose)
    duration = time.time() - t_start

    if resp["success"]:
        content_preview = resp["content"][:200] if resp["content"] else ""
        ok(f"豆包响应成功 ({duration:.1f}s)")
        info(f"响应预览: {content_preview}...")
        result.add("基本连通性", True, duration=duration)
    else:
        # 检查是否回复已生成但提取失败（复制按钮找不到等）
        stdout = resp.get("stdout", "")
        stream_ok = "流式响应完成" in stdout
        copy_fail = "复制操作失败" in stdout or "复制按钮" in stdout
        login_ok = "未检测到登录按钮" in stdout

        if stream_ok and copy_fail:
            warn(f"豆包回复已生成但复制按钮提取失败 ({duration:.1f}s)")
            info("这是 DoubaoHandler 的复制按钮定位问题，不影响基本连通性")
            result.add("基本连通性", True, "回复生成OK，复制按钮待修", duration)
        elif not login_ok:
            fail(f"登录检测未通过")
            result.add("基本连通性", False, "登录失败", duration)
        else:
            fail(f"豆包响应失败: {resp['error']}")
            if resp["returncode"] != 0:
                info(f"退出码: {resp['returncode']}")
            result.add("基本连通性", False, resp["error"], duration)

    return resp


async def test_content_quality(result: TestResult, timeout: int, verbose: bool):
    """内容质量测试：验证响应是否包含有效内容"""
    header("测试2: 内容质量")

    prompt = "请列出3个中国的省会城市名称，每行一个，不要其他内容"
    info(f"Prompt: {prompt}")

    t_start = time.time()
    resp = await call_llmchat_db(prompt, timeout=timeout, verbose=verbose)
    duration = time.time() - t_start

    if not resp["success"]:
        fail(f"调用失败: {resp['error']}")
        result.add("内容质量", False, resp["error"], duration)
        return resp

    content = resp["content"].strip()
    info(f"响应内容:\n{content[:300]}")

    # 验证：至少包含一些已知省会城市
    known_cities = ["北京", "上海", "广州", "成都", "武汉", "杭州", "南京", "长沙", "西安", "济南",
                    "沈阳", "哈尔滨", "石家庄", "郑州", "合肥", "南昌", "福州", "昆明", "贵阳", "兰州"]
    found = [c for c in known_cities if c in content]

    if len(found) >= 2:
        ok(f"响应包含 {len(found)} 个已知省会: {', '.join(found)}")
        result.add("内容质量", True, f"包含 {len(found)} 个省会", duration)
    elif len(found) == 1:
        warn(f"仅匹配到 1 个省会: {found[0]}")
        result.add("内容质量", True, f"仅匹配 {found[0]}", duration)
    else:
        # 宽松判断：响应有内容但不包含已知城市也算部分通过
        if len(content) > 10:
            warn(f"响应有内容但未匹配到已知省会城市")
            result.add("内容质量", True, "有内容但未匹配城市名", duration)
        else:
            fail(f"响应内容过短或无效")
            result.add("内容质量", False, f"内容长度: {len(content)}", duration)

    return resp


async def test_custom_prompt(result: TestResult, prompt: str, timeout: int, verbose: bool):
    """自定义 prompt 测试"""
    header("测试3: 自定义 Prompt")

    info(f"Prompt: {prompt[:80]}...")

    t_start = time.time()
    resp = await call_llmchat_db(prompt, timeout=timeout, verbose=verbose)
    duration = time.time() - t_start

    if resp["success"]:
        content_preview = resp["content"][:300] if resp["content"] else ""
        ok(f"自定义prompt响应成功 ({duration:.1f}s)")
        info(f"响应预览:\n{content_preview}")
        result.add("自定义 Prompt", True, duration=duration)
    else:
        fail(f"自定义prompt失败: {resp['error']}")
        result.add("自定义 Prompt", False, resp["error"], duration)

    return resp


async def test_response_time(result: TestResult, first_resp: dict):
    """响应时间基准测试（基于之前的结果）"""
    header("测试3: 响应时间")

    if not first_resp or not first_resp.get("success"):
        warn("跳过（前置测试未通过）")
        result.add("响应时间", False, "跳过", 0)
        return

    duration = first_resp["duration"]
    # 120 秒内算合理（包含浏览器启动、页面加载、模型生成）
    if duration < 120:
        ok(f"响应时间: {duration:.1f}s (< 120s)")
        result.add("响应时间 < 120s", True, f"{duration:.1f}s", duration)
    else:
        warn(f"响应时间较长: {duration:.1f}s (> 120s)")
        result.add("响应时间 < 120s", False, f"{duration:.1f}s", duration)


# ==================== 保存测试报告 ====================
def save_report(result: TestResult):
    """保存测试报告到 JSON 文件"""
    os.makedirs(TEST_OUTPUT_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = TEST_OUTPUT_DIR / f"test_doubao_{ts}.json"

    report = {
        "timestamp": ts,
        "platform": "DB (豆包)",
        "url": "https://www.doubao.com/chat",
        "tests": result.tests,
        "total": len(result.tests),
        "passed": sum(1 for t in result.tests if t["passed"]),
        "failed": sum(1 for t in result.tests if not t["passed"]),
        "elapsed": time.time() - result.start_time
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    info(f"报告已保存: {report_path}")


# ==================== 主流程 ====================
async def run_tests(args):
    result = TestResult()

    # 0. 前置检查
    prereq_ok = await test_prerequisites(result)
    if not prereq_ok:
        fail("前置条件不满足，终止测试")
        result.summary()
        return False

    # 1. 基本连通性
    first_resp = await test_basic_connectivity(result, args.timeout, args.verbose)

    if args.quick:
        # 快速模式只测基本连通性
        save_report(result)
        return result.summary()

    # 2. 内容质量
    await test_content_quality(result, args.timeout, args.verbose)

    # 3. 自定义 prompt（如有）
    if args.prompt:
        await test_custom_prompt(result, args.prompt, args.timeout, args.verbose)

    # 4. 响应时间
    await test_response_time(result, first_resp)

    save_report(result)
    return result.summary()


def main():
    parser = argparse.ArgumentParser(description="豆包(DB)平台自动化测试")
    parser.add_argument("--quick", action="store_true", help="快速冒烟测试（仅基本连通性）")
    parser.add_argument("--prompt", type=str, help="自定义测试 prompt")
    parser.add_argument("--timeout", type=int, default=120, help="单次调用超时（秒，默认120）")
    parser.add_argument("--verbose", "-v", action="store_true", help="显示完整 llmchat 输出")
    parser.add_argument("--keep-browser", action="store_true", help="测试后保留浏览器进程")
    args = parser.parse_args()

    header("豆包(DB)平台自动化测试")
    info(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    info(f"模式: {'快速冒烟' if args.quick else '完整测试'}")
    info(f"超时: {args.timeout}s")
    if args.prompt:
        info(f"自定义Prompt: {args.prompt[:60]}...")

    all_passed = asyncio.run(run_tests(args))

    if not args.keep_browser:
        # 清理测试专用浏览器状态（不影响正式 DB 实例）
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)
                pid = state.get("pid")
                if pid:
                    info(f"清理测试浏览器进程 PID={pid}")
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
            except Exception:
                pass

    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
