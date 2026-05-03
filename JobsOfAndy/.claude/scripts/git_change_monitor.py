#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Git 代码改动监测守护进程
每1小时扫描主仓库和 libs 子仓库，发现未提交改动或未跟踪代码文件时显性提示用户提交。

用法:
  python git_change_monitor.py          # 守护进程模式（每小时循环）
  python git_change_monitor.py --once   # 单次检查模式
"""

import os
import sys
import io
import time
import subprocess
from pathlib import Path
from datetime import datetime

# Windows 终端 UTF-8 支持
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# ==================== 配置 ====================
REPOS = [
    ("主仓库", "D:/OpenClaw"),
    ("共享库", "D:/OpenClaw/JobsOfAndy/libs"),
]

CODE_EXTS = {'.py', '.js', '.html', '.css', '.sh', '.bat', '.yaml', '.yml'}

# 排除的报告类/运行时产物模式
SKIP_PATTERNS = ('_report.json', '_results.json', '.server.pid', 'PYEOF')

LOG_FILE = Path("D:/OpenClaw/JobsOfAndy/.claude/git_monitor.log")


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def send_notification(title, message):
    """尝试发送 Windows 桌面通知，失败则回退到日志记录。"""
    notified = False

    # 方案1: win10toast
    try:
        from win10toast import ToastNotifier
        toaster = ToastNotifier()
        toaster.show_toast(title, message, duration=15, threaded=True)
        notified = True
    except Exception:
        pass

    # 方案2: plyer
    if not notified:
        try:
            from plyer import notification
            notification.notify(title=title, message=message, timeout=15)
            notified = True
        except Exception:
            pass

    # 方案3: Windows 原生 PowerShell 弹窗
    if not notified:
        try:
            subprocess.run(
                [
                    "powershell",
                    "-Command",
                    f'Add-Type -AssemblyName System.Windows.Forms; '
                    f'[System.Windows.Forms.MessageBox]::Show("{message}", "{title}")',
                ],
                capture_output=True,
                timeout=10,
            )
            notified = True
        except Exception:
            pass

    if not notified:
        log(f"[通知] {title}: {message}")


def run_git_status(repo_path):
    """返回 (modified_files, untracked_code_files)"""
    result = subprocess.run(
        ["git", "status", "--short"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    modified = []
    untracked_code = []

    for line in result.stdout.splitlines():
        if not line or len(line) < 3:
            continue
        status = line[:2]
        filepath = line[3:]

        if "M" in status or "A" in status or "D" in status:
            modified.append(filepath)
        elif status.startswith("?"):
            # 排除运行时产物
            if any(p in filepath for p in SKIP_PATTERNS):
                continue
            ext = Path(filepath).suffix.lower()
            if ext in CODE_EXTS:
                untracked_code.append(filepath)

    return modified, untracked_code


def check_once():
    has_changes = False
    details = []

    for repo_name, repo_path in REPOS:
        if not Path(repo_path).exists():
            continue

        modified, untracked_code = run_git_status(repo_path)

        if modified or untracked_code:
            has_changes = True
            details.append(f"\n【{repo_name}】{repo_path}")
            if modified:
                details.append(f"  已修改未提交 ({len(modified)} 个):")
                for f in modified[:10]:
                    details.append(f"    - {f}")
                if len(modified) > 10:
                    details.append(f"    ... 还有 {len(modified)-10} 个")
            if untracked_code:
                details.append(f"  未跟踪代码文件 ({len(untracked_code)} 个):")
                for f in untracked_code[:10]:
                    details.append(f"    - {f}")
                if len(untracked_code) > 10:
                    details.append(f"    ... 还有 {len(untracked_code)-10} 个")

    if has_changes:
        summary = "发现未提交的代码改动，请及时提交！"
        detail_text = "\n".join(details)
        log("=" * 50)
        log(summary)
        log(detail_text)
        log("=" * 50)
        send_notification("Git 改动提醒", summary + "\n" + detail_text[:250])
    else:
        log("扫描完成：无未提交改动")

    return has_changes


def main():
    log("=" * 50)
    log("Git 代码改动监测守护进程启动")
    log(f"监测仓库: {[n for n, _ in REPOS]}")
    log(f"日志文件: {LOG_FILE}")
    log("按 Ctrl+C 停止")
    log("=" * 50)

    # 启动时立即检查一次
    check_once()

    while True:
        log("下次扫描: 1小时后...")
        time.sleep(3600)
        check_once()


if __name__ == "__main__":
    if "--once" in sys.argv:
        check_once()
    else:
        try:
            main()
        except KeyboardInterrupt:
            log("\n守护进程已停止")
            sys.exit(0)
