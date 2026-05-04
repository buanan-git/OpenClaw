#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cron_uat_check.py - 定时任务UAT巡检脚本
=========================================
被 cron 定时任务调用，自包含执行。无需 Claude 会话上下文。

工作流程:
  1. 读取 wsl_status.json -> 检查 code_ready && cycle_count > last_processed
  2. 读取 windows_status.json -> 检查 test_instructions 中的排除项
  3. 有任务 -> 打包(如需要) + 只运行 uat_playwright_test.py + 写结果
  4. 无任务 -> 更新 windows_status.json 为 idle + 写入 communication.log
  5. 每次运行（含 idle）自动清理残留测试进程；Chrome 浏览器窗口在单次迭代内复用，
     仅当需要重新打包(build)时才清理 Chrome（新程序需要全新浏览器环境）

用法:
  python cron_uat_check.py               # 正常巡检
  python cron_uat_check.py --cleanup     # 仅清理僵尸进程，不执行巡检

被 cron 任务调用方式:
  python D:/OpenClaw/JobsOfAndy/.claude/sync/cron_uat_check.py

注意:
  - 不会创建 detached 孤儿进程。在 Claude Code REPL 中运行时随会话退出而终止。
  - 定时任务触发走系统调度，直接在子 shell 中执行，无需 detach。
"""
import os
import sys
import json
import re
import time
import subprocess
import urllib.request
from datetime import datetime
from pathlib import Path

# ==================== 路径配置 ====================
SYNC_DIR = Path("D:/OpenClaw/JobsOfAndy/.claude/sync")
PROJECT_DIR = Path("D:/OpenClaw/JobsOfAndy/MultiLLMSearch")
LIBS_DIR = Path("D:/OpenClaw/JobsOfAndy/libs")

WINDOWS_STATUS = SYNC_DIR / "windows_status.json"
WSL_STATUS = SYNC_DIR / "wsl_status.json"

RUNS_PER_CYCLE = 1  # 定时任务只跑1轮（完整验证由手动触发）
BUILD_TIMEOUT = 600
TEST_TIMEOUT = 1800  # 动态超时后最大3×180s=540s，1800s留足余量
SERVER_TIMEOUT = 60

# PID锁文件（防止cron实例重叠执行）
PID_FILE = SYNC_DIR / "cron_uat_check.pid"
# 空闲退避状态文件
IDLE_STATE_FILE = SYNC_DIR / "cron_idle_state.json"

# ==================== 工具函数 ====================

def log(msg, level="INFO"):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level}] {msg}")


def read_json(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        log(f"读取文件失败 {path}: {e}", "ERROR")
        return None


def write_json(path, data):
    try:
        data["timestamp"] = datetime.now().isoformat()
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        log(f"写入文件失败 {path}: {e}", "ERROR")
        return False


def append_comm_log(message):
    log_file = SYNC_DIR / "communication.log"
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00")
    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] windows_claude_cc4qa(cron): {message}\n")
    except Exception:
        pass
    log(f"[comm.log] {message}")


def acquire_pid_lock():
    """PID文件锁：防止多个cron实例重叠执行。

    返回 True 表示获得锁，False 表示已有实例在运行。
    """
    if not PID_FILE.exists():
        PID_FILE.write_text(str(os.getpid()), encoding='utf-8')
        return True

    try:
        old_pid = int(PID_FILE.read_text(encoding='utf-8').strip())
        # 检查进程是否存活
        cr = subprocess.run(
            ["tasklist", "/FI", f"PID eq {old_pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        if str(old_pid) in cr.stdout:
            log(f"检测到已有 cron 实例运行中 (PID={old_pid})，跳过本次执行", "WARNING")
            return False
        else:
            # 僵尸PID，覆盖
            log(f"覆盖僵尸PID锁 (old_pid={old_pid})")
            PID_FILE.write_text(str(os.getpid()), encoding='utf-8')
            return True
    except (ValueError, OSError) as e:
        log(f"PID锁读取异常 ({e})，重新获取", "WARNING")
        PID_FILE.write_text(str(os.getpid()), encoding='utf-8')
        return True


def release_pid_lock():
    """释放PID锁（仅当自己持有时才释放）"""
    try:
        if PID_FILE.exists():
            cur = PID_FILE.read_text(encoding='utf-8').strip()
            if cur == str(os.getpid()):
                PID_FILE.unlink(missing_ok=True)
                log("PID锁已释放")
    except Exception as e:
        log(f"释放PID锁异常: {e}", "WARNING")


def read_idle_state():
    """读取空闲退避状态"""
    try:
        if IDLE_STATE_FILE.exists():
            with open(IDLE_STATE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return {"consecutive_idle": 0, "current_interval": 5}


def write_idle_state(state):
    """写入空闲退避状态"""
    try:
        state["timestamp"] = datetime.now().isoformat()
        with open(IDLE_STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log(f"写入空闲状态异常: {e}", "WARNING")


def is_server_running(host="localhost", port=8082, timeout=3):
    try:
        req = urllib.request.Request(f"http://{host}:{port}/", method="GET")
        resp = urllib.request.urlopen(req, timeout=timeout)
        return resp.status == 200
    except Exception:
        return False


def kill_port(port=8082):
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        for line in result.stdout.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                parts = line.strip().split()
                if parts and parts[-1].isdigit():
                    subprocess.run(["taskkill", "/F", "/PID", parts[-1]],
                                   capture_output=True, text=True, check=False,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                    time.sleep(1)
    except Exception:
        pass


def cleanup_chrome():
    """清理Chrome残留：lockfile + CDP端口僵尸进程"""
    # lockfile
    for lock in PROJECT_DIR.glob("chrome_data_*/lockfile"):
        try:
            lock.unlink()
            log(f"清理lockfile: {lock}")
        except Exception:
            pass

    # CDP端口进程
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        killed = set()
        for line in result.stdout.splitlines():
            for port in range(9222, 9300):
                if f":{port}" in line and "LISTENING" in line:
                    parts = line.strip().split()
                    pid = parts[-1] if parts else ""
                    if pid.isdigit() and pid not in killed:
                        cr = subprocess.run(
                            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                            capture_output=True, text=True, timeout=5,
                            creationflags=subprocess.CREATE_NO_WINDOW
                        )
                        if "chrome" in cr.stdout.lower():
                            subprocess.run(["taskkill", "/F", "/PID", pid],
                                           capture_output=True, text=True, check=False,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                            log(f"清理僵尸Chrome PID={pid} (CDP端口{port})")
                            killed.add(pid)
    except Exception as e:
        log(f"清理Chrome异常: {e}", "WARNING")
    time.sleep(2)


def cleanup_stale_test_processes():
    """清理残留的测试子进程（上一个会话中断遗留的孤儿进程）"""
    log("检查残留测试进程...")
    cleaned = 0

    # 1. 杀 uat_playwright_test.py 进程
    try:
        result = subprocess.run(
            ["wmic", "process", "where", "name='python.exe'", "get", "processid,commandline", "/format:csv"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        for line in result.stdout.splitlines():
            if "uat_playwright_test" in line and "cron_uat_check" not in line:
                parts = line.split(",")
                for part in parts:
                    if part.strip().isdigit():
                        pid = int(part.strip())
                        if pid != os.getpid():
                            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                           capture_output=True, text=True, check=False,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                            log(f"杀残留 uat_playwright_test PID={pid}")
                            cleaned += 1
                        break
    except Exception as e:
        log(f"wmic查询异常(非关键): {e}", "WARNING")

    # 2. 杀 llmchat_final.py 孤儿进程（由 uat_playwright 启动但父进程已消失的）
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        for line in result.stdout.splitlines():
            if "LISTENING" not in line:
                continue
            parts = line.strip().split()
            if not parts or not parts[-1].isdigit():
                continue
            pid = int(parts[-1])

            port_match = False
            for p in range(9222, 9300):
                if f":{p}" in line:
                    port_match = True
                    break
            if not port_match:
                continue

            # 查进程是否为 llmchat_final.py
            try:
                cr = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                    capture_output=True, text=True, timeout=5,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
                if "python" not in cr.stdout.lower():
                    continue
                # 通过 wmic 查 commandline
                cr2 = subprocess.run(
                    ["wmic", "process", "where", f"processid={pid}", "get", "commandline", "/format:csv"],
                    capture_output=True, text=True, timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                if "llmchat_final" in cr2.stdout:
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                   capture_output=True, text=True, check=False,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                    log(f"杀残留 llmchat_final PID={pid} (CDP端口)")
                    cleaned += 1
                    log(f"杀残留 llmchat_final PID={pid} (CDP端口)")
                    cleaned += 1
            except Exception:
                continue
    except Exception as e:
        log(f"llmchat清理异常(非关键): {e}", "WARNING")

    if cleaned:
        log(f"已清理 {cleaned} 个残留进程")
        time.sleep(2)
    else:
        log("无残留测试进程")
    return cleaned


def start_server():
    """启动 main.py 服务，返回 (proc, error)"""
    kill_port(8082)
    proc = subprocess.Popen(
        [sys.executable, str(PROJECT_DIR / "main.py"), "--no-browser"],
        cwd=str(PROJECT_DIR),
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )
    start = time.time()
    for i in range(SERVER_TIMEOUT):
        time.sleep(1)
        if proc.poll() is not None:
            err = proc.stderr.read().decode('utf-8', errors='replace')[:500] if proc.stderr else ""
            proc.stderr.close()
            return None, f"进程启动后{i+1}s退出(rc={proc.returncode}): {err}"
        if is_server_running():
            elapsed = time.time() - start
            log(f"服务启动成功 (pid={proc.pid}, {elapsed:.0f}s)")
            if proc.stderr:
                proc.stderr.close()
            return proc, None
    proc.kill()
    return None, f"服务启动超时({SERVER_TIMEOUT}s)"


def stop_server(proc):
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=10)
        log(f"服务已停止 (pid={proc.pid})")
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_build():
    """执行打包，返回是否成功"""
    log("开始打包...")
    build_script = PROJECT_DIR / "scripts" / "build.py"
    if not build_script.exists():
        log("打包脚本不存在", "ERROR")
        return False
    try:
        result = subprocess.run(
            [sys.executable, str(build_script), "--skip-mac-export", "--skip-deps"],
            cwd=str(PROJECT_DIR),
            creationflags=subprocess.CREATE_NO_WINDOW,
            capture_output=True, text=False, timeout=BUILD_TIMEOUT
        )
        if result.returncode != 0:
            err = result.stderr.decode('utf-8', errors='replace')[-200:] if result.stderr else "无输出"
            log(f"打包失败: {err}", "ERROR")
            return False
        log("打包成功")
        return True
    except subprocess.TimeoutExpired:
        log("打包超时", "ERROR")
        return False
    except Exception as e:
        log(f"打包异常: {e}", "ERROR")
        return False


# ==================== P4: 增量打包 ====================

BUILD_HASH_FILE = SYNC_DIR / "cron_build_hash.json"


def compute_source_hashes():
    """计算影响打包的源文件 MD5 哈希"""
    import hashlib
    hashes = {}
    key_files = [
        PROJECT_DIR / "main.py",
        PROJECT_DIR / "scripts" / "multi_search.py",
        LIBS_DIR / "tokenless" / "llmchat_final.py",
        LIBS_DIR / "tokenless" / "llmapi_v10.py",
        LIBS_DIR / "tokenless" / "config_loader.py",
        LIBS_DIR / "browser" / "browser_automation.py",
        LIBS_DIR / "browser" / "kb_publisher.py",
    ]
    for f in key_files:
        if f.exists():
            hashes[str(f)] = hashlib.md5(f.read_bytes()).hexdigest()
    return hashes


def needs_build():
    """通过源码 hash 比较判断是否需要重新打包"""
    new_hashes = compute_source_hashes()
    old_hashes = {}
    if BUILD_HASH_FILE.exists():
        try:
            old_hashes = json.loads(BUILD_HASH_FILE.read_text(encoding='utf-8'))
            # 排除 last_build_time 元数据字段，只比较源码 hash
            old_hashes = {k: v for k, v in old_hashes.items() if k != "last_build_time"}
        except Exception:
            pass
    return new_hashes != old_hashes


def save_build_hashes():
    """打包成功后保存当前源文件 hash"""
    hashes = compute_source_hashes()
    hashes["last_build_time"] = datetime.now().isoformat()
    BUILD_HASH_FILE.write_text(json.dumps(hashes, indent=2, ensure_ascii=False), encoding='utf-8')


def run_uat_test(server_proc, fix_mode=False, extra_args=None, skip_aggregation=True, clear_report=False):
    """执行 UAT 测试，返回 (summary_dict, success_bool)

    Args:
        extra_args: 额外的 CLI 参数列表（如 ["--platforms", "CD", "DB", "--prompt-id", "black_hole"]）
        skip_aggregation: 是否跳过聚合分析（聚合功能已稳定，默认跳过以节省时间）
        clear_report: 测试前删除旧的 uat_web_mode_report.json，防止回退到陈旧数据
    """
    test_script = PROJECT_DIR / "test" / "uat_playwright_test.py"
    if not test_script.exists():
        return {"error": "测试脚本不存在"}, False

    # 清除旧报告（防止被回退逻辑误用，E 阶段专用）
    if clear_report:
        report_path = PROJECT_DIR / "uat_web_mode_report.json"
        if report_path.exists():
            try:
                report_path.unlink()
                log("  已清除旧 uat_web_mode_report.json（防止 E 阶段回退）")
            except Exception as e:
                log(f"  清除旧报告失败: {e}", "WARNING")

    log("执行 uat_playwright_test.py...")
    cmd = [sys.executable, str(test_script), "--rounds", str(RUNS_PER_CYCLE), "--headed"]
    if skip_aggregation:
        cmd.append("--skip-aggregation")
    if fix_mode:
        cmd.append("--fix-mode")
    if extra_args:
        cmd.extend(extra_args)

    log(f"  CLI: {' '.join(str(a) for a in cmd)}")
    try:
        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_DIR),
            creationflags=subprocess.CREATE_NO_WINDOW,
            capture_output=True, text=False, timeout=TEST_TIMEOUT
        )

        # 解析 __RESULT_JSON__（使用 UTF-8 解码，避免 Windows GBK 编码问题）
        output = result.stdout.decode('utf-8', errors='replace') + result.stderr.decode('utf-8', errors='replace')
        match = re.search(r'__RESULT_JSON__(\{.*\})', output, re.DOTALL)
        summary = None
        if match:
            try:
                summary = json.loads(match.group(1))
                log(f"UAT: {summary.get('successful_tests', 0)}/{summary.get('total_tests', 0)} "
                    f"({summary.get('success_rate', 0):.1f}%)")
            except json.JSONDecodeError:
                log("__RESULT_JSON__ 解析失败", "WARNING")

        # 补充读取报告文件
        report_path = PROJECT_DIR / "uat_web_mode_report.json"
        if report_path.exists():
            try:
                with open(report_path, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                s = report.get("summary", {})
                # 优先用报告中的数据
                if not summary:
                    summary = s
                log(f"报告补充: {s.get('successful_tests', 0)}/{s.get('total_tests', 0)} "
                    f"聚合 {s.get('aggregate_success', 0)}/{s.get('total_aggregates', 0)}")
            except Exception as e:
                log(f"读取报告异常: {e}", "WARNING")

        if summary:
            return summary, True
        return {"error": "未找到测试结果"}, False

    except subprocess.TimeoutExpired:
        log("UAT测试超时", "ERROR")
        return {"error": "UAT超时"}, False
    except Exception as e:
        log(f"UAT异常: {e}", "ERROR")
        return {"error": str(e)}, False


# ==================== 看门狗辅助函数 ====================

def _is_testing_timed_out(win_status_data, max_minutes=30):
    """检查 testing 状态是否超时（进程异常退出导致 testing 卡死时触发）"""
    ts = win_status_data.get("timestamp", "")
    if not ts:
        return False
    try:
        testing_time = datetime.fromisoformat(ts)
        elapsed = (datetime.now() - testing_time).total_seconds()
        return elapsed > max_minutes * 60
    except Exception:
        return False


# ==================== 主流程 ====================

def check_and_run():
    """主入口：检查WSL状态 → 执行UAT测试 → 写结果"""
    log("=== cron_uat_check 启动 ===")

    # ⚡ P0: 每次运行先清理残留测试进程（不清理 Chrome，单次迭代内复用）
    cleanup_stale_test_processes()

    # ========== P0: PID锁（防止cron实例重叠） ==========
    if not acquire_pid_lock():
        return 1

    try:
        return _do_check_and_run()
    finally:
        release_pid_lock()


def _do_check_and_run():
    """实际逻辑体（在PID锁保护下执行）"""

    # 1. 读取WSL状态
    wsl = read_json(WSL_STATUS)
    if not wsl:
        log("无法读取 wsl_status.json", "ERROR")
        return 1

    wsl_cycle = wsl.get("cycle_count", 0)
    wsl_status = wsl.get("task_status", "")
    code_changes = wsl.get("code_changes", {})

    # 2. 读取Windows状态 + 排除的平台列表
    win = read_json(WINDOWS_STATUS) or {}
    last_processed = win.get("last_processed_wsl_cycle", 0)
    test_instructions = (win.get("shared_data", {}) or {}).get("test_instructions", {})

    # 读取排除的平台（流控等），同时过滤掉空/无效项
    excluded_platforms_raw = (win.get("user_instructions", {}) or {}).get("excluded_platforms", {})
    excluded_platforms = {k for k, v in excluded_platforms_raw.items() if v and v.get("reason")}

    log(f"WSL: cycle={wsl_cycle}, status={wsl_status}")
    log(f"WIN: last_processed={last_processed}, cycle_count={win.get('cycle_count', 0)}, win_status={win.get('task_status', '')}")
    if excluded_platforms:
        log(f"排除平台: {sorted(excluded_platforms)}")

    # 3. 检查是否有新任务
    # ⚠️ 防止 re-detection 竞态：WIN 已是 testing/testing_c_passed 时跳过
    win_status = win.get("task_status", "")
    if win_status in ("testing", "testing_c_passed") and wsl_cycle == win.get("cycle_count", 0):
        # ⚡ P0: 看门狗 — 检查 testing 是否超时（进程被连带杀死后自动恢复）
        if _is_testing_timed_out(win, max_minutes=30):
            log(f"⛔ testing 看门狗触发: cycle={wsl_cycle} status={win_status} 超时(>{30}min)，强制重置为 test_failed", "WARNING")
            append_comm_log(f"testing 看门狗: cycle={wsl_cycle} {win_status} 超时(>{30}min)，强制重置")
            win["task_status"] = "test_failed"
            win["last_processed_wsl_cycle"] = wsl_cycle  # 标记已处理，防止无限重试
            win["last_update"] = f"看门狗: {win_status} 超时(>30min)自动重置为 test_failed"
            write_json(WINDOWS_STATUS, win)
            # 继续执行后续逻辑（当前 cycle 不会再被检测到，因为 last_processed 已更新）
        else:
            append_comm_log(f"skip cycle={wsl_cycle}: WIN {win_status}")
            log(f"WIN 正在 {win_status} 中(cycle={wsl_cycle})，跳过重复检测", "WARNING")
            return 0

    # ⚠️ 失败状态处理：若 WIN 已记录该 cycle 且处于失败状态，
    # 仅在 WSL 不再是 code_ready 时跳过；若 WSL 重新提交了 code_ready，允许重试
    if (wsl_cycle == win.get("cycle_count", 0)
        and win_status in ("smoke_test_failed", "build_failed", "test_failed")):
        if wsl_status != "code_ready":
            append_comm_log(f"skip cycle={wsl_cycle}: {win_status}")
            log(f"WIN 已处理过 cycle={wsl_cycle} (status={win_status}) 且 WSL 不是 code_ready，跳过", "WARNING")
            return 0
        append_comm_log(f"retry cycle={wsl_cycle}: {win_status}→code_ready")
        log(f"WIN 处于 {win_status} 但 WSL 重新提交了 code_ready，允许重试", "WARNING")

    if wsl_status != "code_ready" or wsl_cycle <= last_processed:
        log("无新任务，保持 idle")

        # ========== P3: 空闲退避策略 ==========
        idle_state = read_idle_state()
        idle_state["consecutive_idle"] += 1

        if idle_state["consecutive_idle"] >= 2:
            # 连续2次idle → 切换到10分钟间隔
            idle_state["current_interval"] = 10
            log(f"空闲退避: 连续{idle_state['consecutive_idle']}次idle，间隔→{idle_state['current_interval']}min")
        if idle_state["consecutive_idle"] >= 5:
            # 连续5次idle → 恢复5分钟间隔（防止无限退避）
            idle_state["current_interval"] = 5
            log(f"空闲恢复: 连续{idle_state['consecutive_idle']}次idle，间隔恢复→{idle_state['current_interval']}min")

        write_idle_state(idle_state)

        # 更新 windows_status.json 时间戳，附带退避信息
        win["task_status"] = "idle"
        win["last_update"] = f"idle (cycle={wsl_cycle},退避:{idle_state['current_interval']}min)"
        win["next_action"] = "idle"
        win["idle_backoff"] = {
            "consecutive_idle": idle_state["consecutive_idle"],
            "current_interval_min": idle_state["current_interval"]
        }
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"idle cycle={wsl_cycle} ≤ {last_processed}")
        return 0

    # 有任务 → 重置空闲退避
    idle_state = read_idle_state()
    if idle_state["consecutive_idle"] > 0:
        idle_state["consecutive_idle"] = 0
        idle_state["current_interval"] = 5
        write_idle_state(idle_state)
        log("空闲退避重置: 检测到新任务")

    # 4. ✅ 检测 cycle_type 决定测试模式
    cycle_type = wsl.get("cycle_type", "fix")  # 默认fix模式（向后兼容）
    is_fix_mode = (cycle_type == "fix")
    log(f"周期类型: {cycle_type} → {'功能性修复模式(Fix Mode)' if is_fix_mode else '正常模式(Normal Mode)'}")

    # 5. 有新任务，执行测试（只跑UAT）
    log(f"新任务: cycle={wsl_cycle} code_ready ({cycle_type})")
    append_comm_log(f"开始 UAT cycle={wsl_cycle}({cycle_type})")

    # 聚合分析跳过策略：默认跳过（已稳定），cc4dev 可通过 require_agg_test: true 强制验证
    wsl_shared = (wsl.get("shared_data", {}) or {})
    skip_aggregation = not wsl_shared.get("require_agg_test", False)
    if skip_aggregation:
        log("聚合分析: 已跳过 (--skip-aggregation)，聚合功能已稳定")
    else:
        log("聚合分析: 按 cc4dev 要求执行 (require_agg_test=true)")

    # 5a. 更新状态为 testing（⚠️ 不更新 last_processed_wsl_cycle，防止中途被杀导致cycle永久丢失）
    change_summary = code_changes.get("changes_summary", "") if code_changes else ""
    win.update({
        "task_status": "testing",
        "cycle_count": wsl_cycle,
        "cycle_type": cycle_type,
        "last_update": f"cron: 检测到WSL cycle={wsl_cycle}({cycle_type})，执行UAT测试",
        "next_action": "执行UAT测试（仅uat_playwright_test.py）",
        "code_changes": code_changes,
    })
    write_json(WINDOWS_STATUS, win)

    # ========== P4: 增量打包 ==========
    if needs_build():
        log("源码有变化，需要重新打包")
        # ⚡ 新build前清理Chrome — 新程序启动需要全新浏览器环境
        cleanup_chrome()
        if not run_build():
            win["task_status"] = "build_failed"
            # ⚠️ 不更新 last_processed_wsl_cycle，让下次 cron 重试
            win["last_update"] = f"cron: 打包失败(cycle={wsl_cycle})"
            write_json(WINDOWS_STATUS, win)
            append_comm_log(f"打包失败(cycle={wsl_cycle})")
            return 1
        save_build_hashes()
    else:
        log("源码无变化，跳过打包（使用上次构建产物）")

    # 5c. 启动服务（Chrome 由 needs_build 中的 cleanup_chrome 处理，不 build 时复用现有 Chrome）
    server_proc, err = start_server()
    if server_proc is None:
        win["task_status"] = "test_failed"
        # ⚠️ 不更新 last_processed_wsl_cycle，让下次 cron 重试
        win["last_update"] = f"服务启动失败: {err}"
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"UAT测试失败(cycle={wsl_cycle}): 服务启动失败")
        return 1

    # 5d. ✅ 检查 smoke_test 信号 → 执行 C→E 流水线（取消 D 定向测试）
    smoke_test = (wsl.get("shared_data", {}) or {}).get("smoke_test")
    summary = None
    ok = False
    pipeline_stage = None  # 'C'=烟雾, 'E'=全量, None=旧版直通

    if smoke_test:
        smoke_platforms = smoke_test.get("platforms", [])
        smoke_prompt = smoke_test.get("prompt", "black_hole")

        # 过滤排除的平台（流控等）
        filtered_platforms = [p for p in smoke_platforms if p not in excluded_platforms]
        if filtered_platforms != smoke_platforms:
            skipped = set(smoke_platforms) - set(filtered_platforms)
            log(f"  [排除] 烟雾测试跳过被排除平台: {sorted(skipped)}")

        log(f"[C] 烟雾测试启动: platforms={filtered_platforms}, prompt={smoke_prompt}")
        append_comm_log(f"[C] 烟雾测试 platforms={filtered_platforms}, prompt={smoke_prompt}")

        # ─── [C] 单平台烟雾测试 ───
        c_args = ["--platforms"] + filtered_platforms + ["--prompt-id", smoke_prompt]
        summary, ok = run_uat_test(server_proc, fix_mode=is_fix_mode, extra_args=c_args, skip_aggregation=skip_aggregation)
        pipeline_stage = 'C'

        def _all_passed(s):
            """检查 summary 中是否全部测试通过"""
            return s and s.get("successful_tests", 0) == s.get("total_tests", 0) and s.get("total_tests", 0) > 0

        if ok and _all_passed(summary):
            log(f"[C] 通过 ({summary.get('successful_tests', 0)}/{summary.get('total_tests', 0)}) → 直接进入 [E] 全量回归")
            append_comm_log(f"[C] 通过，继续 [E]")

            # ⚡ P1: C 阶段中间状态持久化（防止 E 阶段崩溃后丢失 C 结果）
            win["task_status"] = "testing_c_passed"
            win["last_update"] = f"[C] 通过 → 进入 [E] (cycle={wsl_cycle})"
            win["cycle_count"] = wsl_cycle
            win["shared_data"]["last_smoke_test"] = {
                "result": "passed",
                "summary": summary,
                "timestamp": datetime.now().isoformat()
            }
            write_json(WINDOWS_STATUS, win)
            log(f"  C 结果已持久化，进入 [E]")

            # ─── [E] 全量 UAT 回归（使用核心6 prompt集 × 排除流控平台） ───
            # E 阶段容忍部分失败（进入正常分析流程）
            e_extra = None
            if excluded_platforms:
                # 全量时过滤排除平台：WEB_MODE_PLATFORMS 中去掉排除项
                all_web = ["DS", "KM", "CD", "DB", "QW", "GPT", "GM"]
                active_platforms = [p for p in all_web if p not in excluded_platforms]
                e_extra = ["--platforms"] + active_platforms
                log(f"  [E 排除] 排除平台: {sorted(excluded_platforms)}，实际测试: {active_platforms}")
            summary, ok = run_uat_test(server_proc, fix_mode=is_fix_mode, extra_args=e_extra, skip_aggregation=skip_aggregation, clear_report=True)
            pipeline_stage = 'E'

            # E 阶段结果验证：防止回退到 C 阶段陈旧报告
            if ok and summary:
                e_actual = summary.get("total_tests", 0)
                # 排除平台后至少应有 len(active_platforms) × 1 prompt 的结果
                e_expected_min = max(5, len(active_platforms)) if excluded_platforms else 6
                if e_actual < e_expected_min:
                    log(f"[E] 结果异常: total_tests={e_actual} < 预期最小值 {e_expected_min}，E 阶段可能未执行或子进程静默失败", "WARNING")
                    # 回退到 C 阶段报告 → 标记 E 阶段重试，不更新 last_processed
                    stop_server(server_proc)
                    win["task_status"] = "test_failed"
                    win["last_update"] = f"E阶段未执行: 仅 {e_actual} 项结果(预期 ≥{e_expected_min})，疑似回退到 C 阶段陈旧报告"
                    win["next_action"] = "需 cc4dev 分析 E 阶段子进程失败原因"
                    write_json(WINDOWS_STATUS, win)
                    append_comm_log(f"[E] failed cycle={wsl_cycle}: E 阶段子进程未执行(仅 {e_actual}/{e_expected_min} 项)")
                    log(f"  → E 阶段验证失败，不更新 last_processed_wsl_cycle")
                    return 1
        else:
            log(f"[C] 烟雾测试失败")
            # 烟雾测试失败 → 直接写失败状态，不更新 last_processed_wsl_cycle
            stop_server(server_proc)
            win["task_status"] = "smoke_test_failed"
            if summary:
                passed = summary.get("successful_tests", 0)
                total = summary.get("total_tests", 0)
                win["last_update"] = f"烟雾测试失败(cycle={wsl_cycle}): {passed}/{total}通过, QW {smoke_prompt}失败"
            else:
                win["last_update"] = f"烟雾测试失败(cycle={wsl_cycle}): 未找到测试结果"
            win["next_action"] = "等待 cc4dev 分析修复"
            win["shared_data"]["last_smoke_test"] = {
                "result": "failed",
                "summary": summary,
                "timestamp": datetime.now().isoformat()
            }
            write_json(WINDOWS_STATUS, win)
            append_comm_log(f"[C] failed cycle={wsl_cycle}: 等待cc4dev修复")
            log(f"  → 流水线C阶段失败，不更新 last_processed_wsl_cycle")
            return 1
    else:
        # 无 smoke_test 信号 → 向后兼容：直接全量 UAT（排除流控平台）
        legacy_extra = None
        if excluded_platforms:
            all_web = ["DS", "KM", "CD", "DB", "QW", "GPT", "GM"]
            active_platforms = [p for p in all_web if p not in excluded_platforms]
            legacy_extra = ["--platforms"] + active_platforms
            log(f"  [legacy 排除] 排除平台: {sorted(excluded_platforms)}，实际测试: {active_platforms}")
        log("无 smoke_test 信号，直接执行全量 UAT（向后兼容）")
        summary, ok = run_uat_test(server_proc, fix_mode=is_fix_mode, extra_args=legacy_extra, skip_aggregation=skip_aggregation)

    # 5e. 停止服务
    stop_server(server_proc)

    # 5f. 写结果（根据流水线阶段差异化处理）
    if ok and summary:
        passed = summary.get("successful_tests", 0)
        total = summary.get("total_tests", 0)
        rate = summary.get("success_rate", 0)
        agg_ok = summary.get("aggregate_success", 0)
        agg_total = summary.get("total_aggregates", 0)
        platforms = summary.get("platforms", [])

        win["task_status"] = "test_completed"
        win["last_processed_wsl_cycle"] = wsl_cycle
        agg_msg = f"聚合{agg_ok}/{agg_total}" if agg_total > 0 else "聚合已跳过(--skip-aggregation)"
        win["last_update"] = f"UAT完成: {passed}/{total}({rate}%), {agg_msg}"
        win["next_action"] = "等待WSL分析结果"

        shared = win.get("shared_data", {}) or {}
        shared["test_results"] = {
            "total": total,
            "passed": passed,
            "success_rate": round(rate, 1),
            "aggregate_success": agg_ok,
            "total_aggregates": agg_total,
            "platforms": platforms,
            "test_type": "uat_playwright_test.py",
            "pipeline_stage": pipeline_stage,
            "aggregation_skipped": agg_total == 0,
        }

        # ========== P2: 性能摘要预提取 ==========
        report_path = PROJECT_DIR / "uat_web_mode_report.json"
        if report_path.exists():
            try:
                with open(report_path, 'r', encoding='utf-8') as f:
                    report = json.load(f)
                rpt_summary = report.get("summary", {})
                shared["performance_summary"] = {
                    "avg_total_ms": rpt_summary.get("avg_total_ms"),
                    "avg_effective_baseline_ms": rpt_summary.get("avg_effective_baseline_ms"),
                    "platform_count": rpt_summary.get("platform_count"),
                    "prompt_count": rpt_summary.get("prompt_count"),
                    "effective_baselines": rpt_summary.get("effective_baselines", {}),
                }
                log(f"P2: 已预提取性能摘要 → {len(shared['performance_summary']['effective_baselines'])} 平台")
            except Exception as e:
                log(f"P2: 读取性能报告异常: {e}", "WARNING")

        # 保留 test_instructions
        if test_instructions:
            shared["test_instructions"] = test_instructions
        win["shared_data"] = shared

        write_json(WINDOWS_STATUS, win)

        result_line = (f"UAT done cycle={wsl_cycle}: {passed}/{total}({rate}%), "
                       f"agg{agg_ok}/{agg_total}, {len(platforms)}p, stage={pipeline_stage or 'legacy'}")
        append_comm_log(result_line)
        log(f"=== {result_line} ===")
    else:
        # 根据流水线阶段设置不同状态
        if pipeline_stage == 'C':
            win["task_status"] = "smoke_test_failed"
            win["last_update"] = f"烟雾测试失败(cycle={wsl_cycle}): {summary.get('error', '平台未通过')}"
            append_comm_log(f"[C] failed cycle={wsl_cycle}")
        else:
            win["task_status"] = "test_failed"
            win["last_update"] = f"UAT失败: {summary.get('error', '未知')}"
            append_comm_log(f"UAT failed cycle={wsl_cycle}: {summary.get('error', '未知')}")

        # ⚠️ C/E 阶段失败不更新 last_processed_wsl_cycle，让下次 cron 重试
        if pipeline_stage in ('C', 'E'):
            if pipeline_stage == 'C':
                log(f"  C failed, skip last_processed")
            else:
                log(f"  E failed, skip last_processed（等待修复重试）")
                win["last_update"] += " (E阶段失败，保留重试机会)"
        else:
            # 旧版/异常：保留 last_processed 更新（防止卡死）
            win["last_processed_wsl_cycle"] = wsl_cycle
            win["last_update"] += " (已标记last_processed避免卡死)"

        write_json(WINDOWS_STATUS, win)
        log(f"=== test failed(cycle={wsl_cycle}, stage={pipeline_stage or 'legacy'}) ===")

    return 0


if __name__ == "__main__":
    if "--cleanup" in sys.argv:
        log("=== cleanup 模式: 仅清理僵尸进程 ===")
        cleanup_stale_test_processes()
        cleanup_chrome()
        log("=== cleanup 完成 ===")
        sys.exit(0)

    try:
        sys.exit(check_and_run())
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as e:
        log(f"未处理异常: {e}", "ERROR")
        append_comm_log(f"cron_uat_check异常: {e}")
        sys.exit(1)