#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
打包测试工具 — 单次执行，配合 CronCreate 调度使用

Windows 侧由 CronCreate 触发，调用 build-and-test 执行一轮打包+测试。
cycle_count 防重入逻辑由 CronCreate prompt 负责，本脚本只做打包+测试+写中间状态。

用法:
  python polling_daemon.py build-and-test        # 打包 + 性能测试（Windows）
  python polling_daemon.py build-on-mac          # 仅 macOS 远程打包（可选）
  python polling_daemon.py status                # 查看两侧状态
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
if sys.platform == "win32":
    SYNC_DIR = Path("D:/OpenClaw/JobsOfAndy/.claude/sync")
    PROJECT_DIR = Path("D:/OpenClaw/JobsOfAndy/MultiLLMSearch")
else:
    SYNC_DIR = Path("/mnt/d/OpenClaw/JobsOfAndy/.claude/sync")
    PROJECT_DIR = Path("/mnt/d/OpenClaw/JobsOfAndy/MultiLLMSearch")

WINDOWS_STATUS = SYNC_DIR / "windows_status.json"
WSL_STATUS = SYNC_DIR / "wsl_status.json"

# ==================== 测试策略配置 ====================
RUNS_PER_CYCLE = 3  # 每轮跑3次取平均值


# ==================== 工具函数 ====================

def log_message(message, level="INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{timestamp}] [{level}] {message}"
    print(log_line)


def read_status(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        log_message(f"读取状态文件失败 {file_path}: {e}", "ERROR")
        return {}


def write_status(file_path, status):
    try:
        status["timestamp"] = datetime.now().isoformat()
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(status, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        log_message(f"写入状态文件失败: {e}", "ERROR")
        return False


def append_communication_log(message):
    """追加协同通信日志"""
    log_file = SYNC_DIR / "communication.log"
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00")
    try:
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"[{ts}] windows_claude_cc4qa: {message}\n")
    except Exception:
        pass


# ==================== 服务生命周期管理 ====================

def is_server_running(host="localhost", port=8082, timeout=3):
    """检测 main.py 服务是否已运行

    访问根路径 /（始终返回 200 HTML），避免用 /api/result 这种
    对未知 id 会返回 404 的路径造成误判。
    """
    try:
        req = urllib.request.Request(f"http://{host}:{port}/", method="GET")
        resp = urllib.request.urlopen(req, timeout=timeout)
        return resp.status == 200
    except Exception:
        return False


def kill_process_on_port(port=8082):
    """强制终止占用指定端口的进程（防止旧进程残留）"""
    try:
        if sys.platform == "win32":
            result = subprocess.run(
                ["netstat", "-ano", "-p", "tcp"],
                capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.splitlines():
                if f":{port}" in line and "LISTENING" in line:
                    parts = line.strip().split()
                    if parts:
                        pid = parts[-1]
                        if pid.isdigit():
                            subprocess.run(["taskkill", "/F", "/PID", pid],
                                           capture_output=True, text=True, check=False)
                            log_message(f"已终止占用端口 {port} 的旧进程 (PID={pid})", "WARNING")
                            time.sleep(1)
        else:
            result = subprocess.run(
                ["lsof", "-ti", f":{port}"],
                capture_output=True, text=True, timeout=10
            )
            if result.stdout.strip():
                for pid in result.stdout.strip().splitlines():
                    subprocess.run(["kill", "-9", pid], capture_output=True, text=True, check=False)
                    log_message(f"已终止占用端口 {port} 的旧进程 (PID={pid})", "WARNING")
                time.sleep(1)
    except Exception as e:
        log_message(f"检查端口 {port} 占用时异常: {e}", "WARNING")


def cleanup_chrome_artifacts(project_dir):
    """清理残留的Chrome进程和CDP端口占用，防止跨环境污染

    清理内容：
    1. chrome_data_*/lockfile（僵尸进程残留的锁文件）
    2. 9222-9299 范围内所有 LISTENING 端口上的 Chrome 进程
    """
    # 1. 清理 lockfile（Windows上Playwright崩溃后常残留）
    try:
        for lockfile in project_dir.glob("chrome_data_*/lockfile"):
            try:
                lockfile.unlink()
                log_message(f"已清理残留lockfile: {lockfile}", "WARNING")
            except Exception:
                pass
    except Exception:
        pass

    # 2. 终止 9222-9299 端口范围内的僵尸Chrome进程
    try:
        if sys.platform == "win32":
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
                            # 确认是 Chrome 进程
                            try:
                                tresult = subprocess.run(
                                    ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                    capture_output=True, text=True, timeout=5
                                )
                                if "chrome" in tresult.stdout.lower():
                                    subprocess.run(["taskkill", "/F", "/PID", pid],
                                                   capture_output=True, text=True, check=False)
                                    log_message(f"已终止僵尸Chrome进程 PID={pid} (端口{port})", "WARNING")
                                    killed.add(pid)
                            except Exception:
                                pass
        else:
            # Linux/WSL: kill chrome/chromium on CDP ports
            result = subprocess.run(
                ["lsof", "-ti"] + [f":{p}" for p in range(9222, 9300)],
                capture_output=True, text=True, timeout=15
            )
            if result.stdout.strip():
                for pid in set(result.stdout.strip().splitlines()):
                    subprocess.run(["kill", "-9", pid], capture_output=True, text=True, check=False)
                    log_message(f"已终止僵尸Chrome进程 PID={pid}", "WARNING")
    except Exception as e:
        log_message(f"清理Chrome端口占用异常: {e}", "WARNING")

    # 3. 给系统一点时间释放端口
    time.sleep(1)


def start_server(main_script, project_dir):
    """后台启动 main.py 服务，等待就绪后返回 (Popen, error_detail) 元组。
    成功: (proc, None)，失败: (None, error_reason)"""
    log_message("启动 main.py 服务...")
    error_detail = None

    # 检查端口是否被占用，先清理
    kill_process_on_port(8082)

    # 启动并捕获 stderr 以便诊断
    proc = subprocess.Popen(
        [sys.executable, str(main_script)],
        cwd=str(project_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE
    )

    # 等待服务就绪（最多60s）
    start_time = time.time()
    for i in range(60):
        time.sleep(1)

        # 检查进程是否还活着
        if proc.poll() is not None:
            stderr_output = proc.stderr.read().decode('utf-8', errors='replace')[:500] if proc.stderr else ""
            error_detail = f"进程启动后{i+1}s退出(rc={proc.returncode}): {stderr_output}"
            log_message(f"服务{error_detail}", "ERROR")
            return None, error_detail

        if is_server_running():
            elapsed = time.time() - start_time
            log_message(f"服务启动成功（pid={proc.pid}，耗时 {elapsed:.0f}s）")
            if proc.stderr:
                proc.stderr.close()
            return proc, None

    # 超时
    error_detail = "服务启动超时（60s），进程仍在运行但端口未就绪"
    log_message(error_detail, "ERROR")
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    return None, error_detail


def stop_server(proc):
    """停止服务进程"""
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=10)
        log_message(f"服务已停止（pid={proc.pid}）")
    except subprocess.TimeoutExpired:
        proc.kill()
        log_message(f"服务已强制终止（pid={proc.pid}）")
    except Exception as e:
        log_message(f"停止服务异常: {e}", "WARNING")


# ==================== macOS 远程打包（可选）====================

def is_mac_available():
    mac_config = SYNC_DIR / "mac_build_config.json"
    if not mac_config.exists():
        return False
    try:
        with open(mac_config, 'r') as f:
            cfg = json.load(f)
        host = cfg.get("host", "")
        if not host:
            return False
        result = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", host, "echo ok"],
            capture_output=True, text=True, timeout=10
        )
        return result.returncode == 0 and "ok" in result.stdout
    except Exception:
        return False


def build_on_mac():
    try:
        mac_config = SYNC_DIR / "mac_build_config.json"
        with open(mac_config, 'r') as f:
            cfg = json.load(f)
        host = cfg.get("host", "")
        remote_path = cfg.get("remote_path", "/tmp/MultiLLMSearch")
        if not host:
            return False
        log_message(f"开始 macOS 远程打包: {host}")
        result = subprocess.run(
            ["ssh", host, f"cd {remote_path} && python scripts/build.py 2>&1"],
            capture_output=True, text=True, timeout=300
        )
        if result.returncode == 0:
            log_message("macOS 打包成功")
        else:
            log_message(f"macOS 打包失败: {result.stderr[:200]}", "WARNING")
        return result.returncode == 0
    except Exception as e:
        log_message(f"macOS 打包异常: {e}", "WARNING")
        return False


# ==================== 测试结果解析 ====================

def read_json_result(result_path):
    """读取 simple_perf_results.json 文件"""
    try:
        with open(result_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        log_message(f"读取结果文件失败 {result_path}: {e}", "WARNING")
        return None


def build_and_test():
    """单轮打包 + 性能测试，完成后写 windows_status.json + 输出 JSON 结果"""
    wsl = read_status(WSL_STATUS)
    wsl_cycle = wsl.get("cycle_count", 0)
    code_changes = wsl.get("code_changes", {})
    change_summary = code_changes.get("change_summary", "未知变更")

    log_message(f"=== 开始打包测试 (WSL cycle={wsl_cycle}, 变更: {change_summary[:60]}...) ===")

    # 更新 Windows 状态为打包中
    windows = read_status(WINDOWS_STATUS)
    windows.update({
        "task_status": "packaging",
        "last_update": f"检测到WSL cycle={wsl_cycle}代码变更: {change_summary[:100]}",
        "next_action": "执行打包 → 运行并发性能测试",
        "code_changes": code_changes
    })
    write_status(WINDOWS_STATUS, windows)

    # Step 1: 打包
    log_message("[Step 1/3] 开始打包...")
    build_script = PROJECT_DIR / "scripts" / "build.py"
    if not build_script.exists():
        log_message(f"打包脚本不存在: {build_script}", "ERROR")
        windows["task_status"] = "build_failed"
        windows["last_update"] = "打包脚本不存在"
        write_status(WINDOWS_STATUS, windows)
        return _fail_result("打包脚本不存在")

    try:
        result = subprocess.run(
            [sys.executable, str(build_script), "--skip-mac-export", "--skip-deps"],
            cwd=str(PROJECT_DIR),
            capture_output=True, text=True, timeout=600
        )
        if result.returncode != 0:
            err = result.stderr[-300:] if result.stderr else "无错误输出"
            log_message(f"打包失败 (rc={result.returncode}): {err}", "ERROR")
            windows["task_status"] = "build_failed"
            windows["last_update"] = f"打包失败: {err[:200]}"
            write_status(WINDOWS_STATUS, windows)
            return _fail_result(f"打包失败: {err[:100]}")
        log_message("[Step 1/3] 打包成功")
    except subprocess.TimeoutExpired:
        log_message("打包超时（600s）", "ERROR")
        windows["task_status"] = "build_failed"
        windows["last_update"] = "打包超时"
        write_status(WINDOWS_STATUS, windows)
        return _fail_result("打包超时（600s）")
    except Exception as e:
        log_message(f"打包异常: {e}", "ERROR")
        windows["task_status"] = "build_failed"
        windows["last_update"] = f"打包异常: {str(e)[:100]}"
        write_status(WINDOWS_STATUS, windows)
        return _fail_result(f"打包异常: {e}")

    # macOS 远程打包（可选）
    if is_mac_available():
        log_message("[可选] macOS 远程打包...")
        build_on_mac()

    # Step 2: 性能测试 × N 轮（自动管理 main.py 服务生命周期）
    windows["task_status"] = "testing"
    windows["last_update"] = "打包完成，清理Chrome/CDP残留后开始性能测试"
    write_status(WINDOWS_STATUS, windows)

    test_script = PROJECT_DIR / "test" / "uat_playwright_test.py"
    main_script = PROJECT_DIR / "main.py"
    if not test_script.exists():
        log_message(f"测试脚本不存在: {test_script}", "ERROR")
        windows["task_status"] = "test_failed"
        windows["last_update"] = "测试脚本不存在"
        write_status(WINDOWS_STATUS, windows)
        return _fail_result("测试脚本不存在")

    # 启动 main.py 服务（如果尚未运行）
    server_proc = None
    # 启动前清理上次测试残留的Chrome进程和CDP端口
    cleanup_chrome_artifacts(PROJECT_DIR)
    if not is_server_running():
        server_proc, start_err = start_server(main_script, PROJECT_DIR)
        if server_proc is None:
            err_msg = f"Web服务启动失败: {start_err}"
            windows["task_status"] = "test_failed"
            windows["last_update"] = err_msg[:200]
            write_status(WINDOWS_STATUS, windows)
            return _fail_result(err_msg)
    else:
        log_message("服务已在运行，跳过启动")

    # 多轮测试：使用 test_uat_web_mode.py 一次完成（内置多prompt多轮支持）
    runs_results = []
    log_message(f"[Step 2/3] === 执行 UAT 测试 ({RUNS_PER_CYCLE}轮) ===")
    windows["last_update"] = "UAT 测试进行中"
    write_status(WINDOWS_STATUS, windows)

    # 每轮前清理Chrome残留
    cleanup_chrome_artifacts(PROJECT_DIR)

    try:
        result = subprocess.run(
            [sys.executable, str(test_script), "--rounds", str(RUNS_PER_CYCLE), "--headless"],
            cwd=str(PROJECT_DIR),
            capture_output=True, text=True, timeout=1800
        )
        output = result.stdout + result.stderr

        # 从 stdout 解析 __RESULT_JSON__
        import re as _re
        result_json_match = _re.search(r'__RESULT_JSON__(\{.*\})', output, _re.DOTALL)
        if result_json_match:
            try:
                summary = json.loads(result_json_match.group(1))
                runs_results.append(summary)
                log_message(f"  UAT: {summary.get('successful_tests', 0)}/{summary.get('total_tests', 0)} "
                           f"({summary.get('success_rate', 0):.1f}%)")
            except json.JSONDecodeError as e:
                log_message(f"  __RESULT_JSON__ 解析失败: {e}", "WARNING")

        # 读取 JSON 报告文件作为补充
        result_path = PROJECT_DIR / "uat_web_mode_report.json"
        run_data = read_json_result(result_path)
        if run_data:
            runs_results.append(run_data.get("summary", run_data))
            s = run_data.get("summary", {})
            log_message(f"  报告: {s.get('successful_tests', 0)}/{s.get('total_tests', 0)} "
                       f"({s.get('success_rate', 0):.1f}%), "
                       f"聚合 {s.get('aggregate_success', 0)}/{s.get('total_aggregates', 0)}")
        elif result_json_match:
            log_message("  报告文件未找到，使用 __RESULT_JSON__ 数据", "WARNING")

    except subprocess.TimeoutExpired:
        log_message("UAT 测试超时（1800s）", "ERROR")
    except Exception as e:
        log_message(f"UAT 测试异常: {e}", "ERROR")
    # 停止服务（所有轮次完成）
    if server_proc is not None:
        stop_server(server_proc)

    # 聚合多轮结果（test_uat_web_mode 格式）
    valid_runs = [r for r in runs_results if r is not None]
    if not valid_runs:
        log_message("所有轮次均失败，无有效测试结果", "ERROR")
        windows["task_status"] = "test_failed"
        windows["last_update"] = "所有轮次均失败"
        write_status(WINDOWS_STATUS, windows)
        return _fail_result("所有测试轮次均失败")

    # 直接从最后有效的 summary 中读取结果
    last_summary = valid_runs[-1]
    total_tests = last_summary.get("total_tests", 0)
    successful_tests = last_summary.get("successful_tests", 0)
    success_rate = last_summary.get("success_rate", 0)
    agg_success = last_summary.get("aggregate_success", 0)
    total_agg = last_summary.get("total_aggregates", 0)

    log_message(f"[Step 2/3] === UAT 测试结果 ===")
    log_message(f"  综合: {successful_tests}/{total_tests} ({success_rate}%)")
    log_message(f"  聚合: {agg_success}/{total_agg} 成功")

    # Step 3: 验证打包产物
    log_message("[Step 3/3] 验证打包产物...")
    release_dirs = list(PROJECT_DIR.glob("release/MultiLLMSearch_v*"))
    if release_dirs:
        latest_release = max(release_dirs, key=os.path.getmtime)
        exe_path = latest_release / "MultiLLMSearch.exe"
        if exe_path.exists():
            log_message(f"[Step 3/3] 验证通过: {exe_path}")

    # 完成 —— CronCreate prompt 负责 cycle_count 管理，这里只写任务结果状态
    passed = successful_tests
    total = total_tests
    rate = success_rate

    log_message(f"=== 打包测试完成: {passed}/{total} ({rate}%), 聚合{agg_success}/{total_agg} ===")

    test_summary = {
        "total": total,
        "passed": passed,
        "success_rate": round(rate, 1),
        "aggregate_success": agg_success,
        "total_aggregates": total_agg,
        "platforms": last_summary.get("platforms", [])
    }

    windows["task_status"] = "test_completed"
    windows["last_update"] = f"打包测试完成: {passed}/{total}通过 ({rate}%), 聚合{agg_success}/{total_agg}"
    windows["next_action"] = "等待WSL分析本轮结果"
    windows["shared_data"] = windows.get("shared_data", {})
    windows["shared_data"].update({
        "packaging": "success",
        "test_results": test_summary
    })
    write_status(WINDOWS_STATUS, windows)

    log_line = f"打包测试完成: {passed}/{total}通过 ({rate}%), 聚合{agg_success}/{total_agg}"
    append_communication_log(log_line)

    # 输出 JSON 结果供 Cron prompt 使用
    print(f"\n__RESULT_JSON__{json.dumps(test_summary, ensure_ascii=False)}")
    return True


def _fail_result(reason):
    """构建失败结果"""
    result = {"total": 0, "passed": 0, "success_rate": 0, "error": reason}
    print(f"\n__RESULT_JSON__{json.dumps(result, ensure_ascii=False)}")
    append_communication_log(f"打包测试失败: {reason}")
    return False


# ==================== 主入口 ====================

def show_status():
    """显示当前两侧状态"""
    print("=" * 50)
    print("Windows 状态:")
    print("=" * 50)
    win = read_status(WINDOWS_STATUS)
    for k in ("instance_id", "task_status", "cycle_count", "last_processed_wsl_cycle",
              "last_update", "next_action", "timestamp"):
        if k in win:
            print(f"  {k}: {win[k]}")
    if "shared_data" in win and "test_results" in win["shared_data"]:
        tr = win["shared_data"]["test_results"]
        print(f"  测试: {tr.get('passed', '?')}/{tr.get('total', '?')} ({tr.get('success_rate', '?')}%)")

    print()
    print("=" * 50)
    print("WSL 状态:")
    print("=" * 50)
    wsl = read_status(WSL_STATUS)
    for k in ("instance_id", "task_status", "cycle_count", "last_processed_win_cycle",
              "last_update", "next_action", "timestamp"):
        if k in wsl:
            print(f"  {k}: {wsl[k]}")
    if "code_changes" in wsl and wsl["code_changes"]:
        print(f"  code_changes: {wsl['code_changes'].get('change_summary', '')}")
    return True


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1].lower()

    if command == "build-and-test":
        success = build_and_test()
        sys.exit(0 if success else 1)

    elif command == "build-on-mac":
        success = build_on_mac()
        sys.exit(0 if success else 1)

    elif command == "status":
        show_status()

    elif command in ("-h", "--help", "help"):
        print(__doc__)

    else:
        print(f"未知命令: {command}")
        print("可用命令: build-and-test, build-on-mac, status")
        sys.exit(1)


if __name__ == "__main__":
    main()