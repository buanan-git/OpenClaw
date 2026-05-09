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

用法:
  python cron_uat_check.py

被 cron 任务调用方式:
  python D:/OpenClaw/JobsOfAndy/.claude/sync/cron_uat_check.py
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

WINDOWS_STATUS = SYNC_DIR / "windows_status.json"
WSL_STATUS = SYNC_DIR / "wsl_status.json"

RUNS_PER_CYCLE = 1  # 定时任务只跑1轮（完整验证由手动触发）
BUILD_TIMEOUT = 600
TEST_TIMEOUT = 1800  # 动态超时后最大3×180s=540s，1800s留足余量
SERVER_TIMEOUT = 60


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
            capture_output=True, text=True, timeout=10
        )
        for line in result.stdout.splitlines():
            if f":{port}" in line and "LISTENING" in line:
                parts = line.strip().split()
                if parts and parts[-1].isdigit():
                    subprocess.run(["taskkill", "/F", "/PID", parts[-1]],
                                   capture_output=True, text=True, check=False)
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
            capture_output=True, text=True, timeout=10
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
                            capture_output=True, text=True, timeout=5
                        )
                        if "chrome" in cr.stdout.lower():
                            subprocess.run(["taskkill", "/F", "/PID", pid],
                                           capture_output=True, text=True, check=False)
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
            capture_output=True, text=True, timeout=10
        )
        for line in result.stdout.splitlines():
            if "uat_playwright_test" in line and "cron_uat_check" not in line:
                parts = line.split(",")
                for part in parts:
                    if part.strip().isdigit():
                        pid = int(part.strip())
                        if pid != os.getpid():
                            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                           capture_output=True, text=True, check=False)
                            log(f"杀残留 uat_playwright_test PID={pid}")
                            cleaned += 1
                        break
    except Exception as e:
        log(f"wmic查询异常(非关键): {e}", "WARNING")

    # 2. 杀 llmchat_final.py 孤儿进程（由 uat_playwright 启动但父进程已消失的）
    try:
        result = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True, text=True, timeout=10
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
                                    capture_output=True, text=True, timeout=5)
                if "python" not in cr.stdout.lower():
                    continue
                # 通过 wmic 查 commandline
                cr2 = subprocess.run(
                    ["wmic", "process", "where", f"processid={pid}", "get", "commandline", "/format:csv"],
                    capture_output=True, text=True, timeout=5
                )
                if "llmchat_final" in cr2.stdout:
                    subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                                   capture_output=True, text=True, check=False)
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
            capture_output=True, text=True, timeout=BUILD_TIMEOUT
        )
        if result.returncode != 0:
            err = result.stderr[-200:] if result.stderr else "无输出"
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


def run_uat_test(server_proc, fix_mode=False):
    """执行 UAT 测试，返回 (summary_dict, success_bool)"""
    test_script = PROJECT_DIR / "test" / "uat_playwright_test.py"
    if not test_script.exists():
        return {"error": "测试脚本不存在"}, False

    log("执行 uat_playwright_test.py...")
    cmd = [sys.executable, str(test_script), "--rounds", str(RUNS_PER_CYCLE), "--headed"]
    if fix_mode:
        cmd.append("--fix-mode")
    try:
        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_DIR),
            capture_output=True, text=True, timeout=TEST_TIMEOUT
        )

        # 解析 __RESULT_JSON__
        output = result.stdout + result.stderr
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
                with open(report_path, 'r') as f:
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


# ==================== 主流程 ====================

def check_and_run():
    """主入口：检查WSL状态 → 执行UAT测试 → 写结果"""
    log("=== cron_uat_check 启动 ===")

    # 0. 清理上一个会话可能遗留的孤儿进程
    cleanup_stale_test_processes()

    # 1. 读取WSL状态
    wsl = read_json(WSL_STATUS)
    if not wsl:
        log("无法读取 wsl_status.json", "ERROR")
        return 1

    wsl_cycle = wsl.get("cycle_count", 0)
    wsl_status = wsl.get("task_status", "")
    code_changes = wsl.get("code_changes", {})

    # 2. 读取Windows状态
    win = read_json(WINDOWS_STATUS) or {}
    last_processed = win.get("last_processed_wsl_cycle", 0)
    test_instructions = (win.get("shared_data", {}) or {}).get("test_instructions", {})

    log(f"WSL: cycle={wsl_cycle}, status={wsl_status}")
    log(f"WIN: last_processed={last_processed}, cycle_count={win.get('cycle_count', 0)}")

    # 3. 检查是否有新任务
    if wsl_status != "code_ready" or wsl_cycle <= last_processed:
        log("无新任务，保持 idle")
        # 更新 windows_status.json 时间戳
        win["task_status"] = "idle"
        win["last_update"] = f"轮询检查无新任务(WSL cycle={wsl_cycle} = {last_processed})"
        win["next_action"] = "idle"
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"轮询: WSL cycle={wsl_cycle} == WIN last_processed={last_processed}, 无新任务")
        return 0

    # 4. ✅ 检测 cycle_type 决定测试模式
    cycle_type = wsl.get("cycle_type", "fix")  # 默认fix模式（向后兼容）
    is_fix_mode = (cycle_type == "fix")
    log(f"周期类型: {cycle_type} → {'功能性修复模式(Fix Mode)' if is_fix_mode else '正常模式(Normal Mode)'}")

    # 5. 有新任务，执行测试（只跑UAT）
    log(f"检测到新任务: WSL cycle={wsl_cycle} code_ready ({cycle_type}模式)")
    append_comm_log(f"检测到WSL cycle={wsl_cycle} code_ready({cycle_type})，开始执行UAT测试")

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

    # 5b. 打包
    if not run_build():
        win["task_status"] = "build_failed"
        win["last_processed_wsl_cycle"] = wsl_cycle
        win["last_update"] = f"cron: 打包失败(cycle={wsl_cycle})"
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"打包失败(cycle={wsl_cycle})")
        return 1

    # 5c. 清理Chrome + 启动服务
    cleanup_chrome()
    server_proc, err = start_server()
    if server_proc is None:
        win["task_status"] = "test_failed"
        win["last_processed_wsl_cycle"] = wsl_cycle
        win["last_update"] = f"服务启动失败: {err}"
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"UAT测试失败(cycle={wsl_cycle}): 服务启动失败")
        return 1

    # 5d. 执行 UAT 测试（根据 cycle_type 决定超时策略）
    summary, ok = run_uat_test(server_proc, fix_mode=is_fix_mode)

    # 5e. 停止服务
    stop_server(server_proc)

    # 5f. 写结果
    if ok and summary:
        passed = summary.get("successful_tests", 0)
        total = summary.get("total_tests", 0)
        rate = summary.get("success_rate", 0)
        agg_ok = summary.get("aggregate_success", 0)
        agg_total = summary.get("total_aggregates", 0)
        platforms = summary.get("platforms", [])

        win["task_status"] = "test_completed"
        win["last_processed_wsl_cycle"] = wsl_cycle
        win["last_update"] = f"UAT完成: {passed}/{total}({rate}%), 聚合{agg_ok}/{agg_total}"
        win["next_action"] = "等待WSL分析结果"

        shared = win.get("shared_data", {}) or {}
        shared["test_results"] = {
            "total": total,
            "passed": passed,
            "success_rate": round(rate, 1),
            "aggregate_success": agg_ok,
            "total_aggregates": agg_total,
            "platforms": platforms,
            "test_type": "uat_playwright_test.py"
        }
        # 保留 test_instructions
        if test_instructions:
            shared["test_instructions"] = test_instructions
        win["shared_data"] = shared

        write_json(WINDOWS_STATUS, win)

        result_line = f"UAT完成 cycle={wsl_cycle}: {passed}/{total}({rate}%), 聚合{agg_ok}/{agg_total}, {len(platforms)}平台"
        append_comm_log(result_line)
        log(f"=== {result_line} ===")
    else:
        win["task_status"] = "test_failed"
        win["last_processed_wsl_cycle"] = wsl_cycle
        win["last_update"] = f"UAT失败: {summary.get('error', '未知')}"
        write_json(WINDOWS_STATUS, win)
        append_comm_log(f"UAT测试失败(cycle={wsl_cycle}): {summary.get('error', '未知')}")
        log(f"=== UAT测试失败(cycle={wsl_cycle}) ===")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(check_and_run())
    except KeyboardInterrupt:
        sys.exit(1)
    except Exception as e:
        log(f"未处理异常: {e}", "ERROR")
        append_comm_log(f"cron_uat_check异常: {e}")
        sys.exit(1)