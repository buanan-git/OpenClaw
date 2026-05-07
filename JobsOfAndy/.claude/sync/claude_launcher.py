"""
Claude instance launcher - process detection + stale lock cleanup.

Responsibilities:
1. Stale lock cleanup (holder process dead)
2. Detect same-role old processes, prompt user for F/K/S action

Cron tasks are managed per-role by Claude instances. Both dev and qa
cron tasks coexist in scheduled_tasks.json as designed by V3 architecture.
"""
import sys
import os
import subprocess
import json
import time
import io

# Fix encoding for Windows cmd.exe (GBK)
if sys.stdout and sys.stdout.encoding and sys.stdout.encoding.upper() in ('GBK', 'CP936'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr and sys.stderr.encoding and sys.stderr.encoding.upper() in ('GBK', 'CP936'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..'))
LOCK_FILE = os.path.normpath(os.path.join(BASE_DIR, '.claude', 'scheduled_tasks.lock'))

# Role definitions
ROLE_SETTINGS = {
    'dev':  ['settings.shared_dev.json', 'settings.local.dev.json', 'settings.local.json'],
    'qa':   ['settings.qa.json', 'settings.local.qa.json'],
}


def get_claude_processes():
    """Get all claude.exe processes via WMI (encoding-safe)"""
    ps_cmd = (
        'Get-CimInstance Win32_Process -Filter "name=\'claude.exe\'" '
        '| Select-Object ProcessId, CommandLine '
        '| ConvertTo-Json'
    )
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-Command', ps_cmd],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=10,
        )
    except subprocess.TimeoutExpired:
        return []

    if not result.stdout.strip():
        return []

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []

    if isinstance(data, dict):
        data = [data]

    procs = []
    for item in data:
        pid = item.get('ProcessId')
        cmd = item.get('CommandLine', '') or ''
        if pid:
            procs.append({'pid': int(pid), 'cmdline': cmd.lower()})
    return procs


def focus_window(pid):
    """Bring window to foreground via Win32 API"""
    ps_script = f'''
    $sig = @'
[DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
[DllImport("user32.dll")] public static extern bool EnumWindows(System.EnumWindowsProc enumProc, int lParam);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out int lpdwProcessId);
'@
    Add-Type -MemberDefinition $sig -Name "Win32Window" -Namespace Win32Functions -PassThru | Out-Null
    $callback = {{
        param($hWnd, $param)
        $p = 0
        [Win32Functions.Win32Window]::GetWindowThreadProcessId($hWnd, [ref]$p) | Out-Null
        if ($p -eq {pid}) {{
            [Win32Functions.Win32Window]::ShowWindowAsync($hWnd, 5) | Out-Null
            [Win32Functions.Win32Window]::SetForegroundWindow($hWnd) | Out-Null
            return $false
        }}
        return $true
    }}
    $gc = [System.Runtime.InteropServices.GCHandle]::Alloc($callback)
    try {{ [Win32Functions.Win32Window]::EnumWindows($callback, 0) | Out-Null }} finally {{ $gc.Free() }}
    '''
    subprocess.run(
        ['powershell', '-NoProfile', '-Command', ps_script],
        capture_output=True, timeout=10,
    )
    print(f"  已聚焦 PID {pid}")


def kill_processes(pids):
    """Force kill specified PIDs"""
    for pid in pids:
        subprocess.run(
            ['taskkill', '/F', '/PID', str(pid)],
            capture_output=True, timeout=5,
        )
        print(f"  已杀掉 PID {pid}")


def is_process_alive(pid):
    """Check if a process with given PID is alive"""
    try:
        result = subprocess.run(
            ['tasklist', '//FI', f'PID eq {pid}', '//NH'],
            capture_output=True, text=True, timeout=5,
            encoding='cp936',
        )
        return str(pid) in result.stdout
    except Exception:
        return False


def cleanup_lock():
    """Remove lock file if holder process is dead"""
    if not os.path.exists(LOCK_FILE):
        return

    try:
        with open(LOCK_FILE, 'r', encoding='utf-8') as f:
            lock = json.load(f)
        holder_pid = lock.get('pid', 0)
        if holder_pid and not is_process_alive(holder_pid):
            os.remove(LOCK_FILE)
            print(f"  [cron] 清理残留锁 (PID {holder_pid} 已死)")
    except (json.JSONDecodeError, OSError):
        pass


def manage_cron_tasks(role):
    """
    Cron isolation: ensure scheduled_tasks.json only contains current role's task.
    1. Remove tasks containing other role's marker
    2. If current role's task doesn't exist, add it
    """
    marker = ROLE_CRON[role]['marker']
    other_role = 'dev' if role == 'qa' else 'qa'
    other_marker = ROLE_CRON[other_role]['marker']

    if not os.path.exists(TASKS_FILE):
        # No tasks file yet - will be created by Claude's CronCreate
        return

    try:
        with open(TASKS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return

    tasks = data.get('tasks', [])
    if not tasks:
        return

    changed = False
    # Remove other-role tasks (check prompt for marker)
    before = len(tasks)
    tasks = [t for t in tasks if other_marker not in t.get('prompt', '')]
    if len(tasks) < before:
        changed = True
        print(f"  [cron] 移除了 {before - len(tasks)} 个 {other_role} 角色定时任务")

    # Check if current role's task exists
    own_exists = any(marker in t.get('prompt', '') for t in tasks)

    if not own_exists:
        # Can't add directly here - cron tasks are managed by Claude's runtime.
        # Instead, write a placeholder with a flag, and let Claude's SessionStart
        # hook or the first CronCreate register it properly.
        # For now, just report the situation.
        print(f"  [cron] 未找到 {role} 角色定时任务 (启动后由 Claude 注册)")
        changed = True  # signal that we need cron setup

    if changed:
        data['tasks'] = tasks
        with open(TASKS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"  [cron] scheduled_tasks.json 已同步")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Claude instance launcher')
    parser.add_argument('--role', required=True, choices=['dev', 'qa'])
    parser.add_argument('--settings', required=True, help='settings file path')
    args = parser.parse_args()

    role = args.role
    role_settings = ROLE_SETTINGS[role]
    role_title = {'dev': 'Claude DEV Instance (cc4dev)', 'qa': 'Claude QA Instance (cc4qa)'}[role]

    current_pid = os.getpid()

    # === Step 1: Clean stale lock ===
    cleanup_lock()

    # === Step 2: Detect same-role old processes ===
    all_procs = get_claude_processes()

    same_role = []
    for p in all_procs:
        pid = p['pid']
        if pid == current_pid:
            continue
        if any(s.lower() in p['cmdline'] for s in role_settings):
            same_role.append(p)

    if same_role:
        print(f"\n发现 {len(same_role)} 个同角色老进程:")
        print("-" * 60)
        for p in same_role:
            print(f"  PID {p['pid']:>6}")
        print("-" * 60)
        print()
        print("  请选择:")
        print("    [F] 聚焦老进程窗口（不启动新实例）")
        print("    [K] 杀掉老进程，启动全新实例")
        print("    [S] 跳过，直接启动新实例（老进程继续保留）")
        print()

        try:
            choice = input("  输入 f/k/s (默认 s): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            choice = 's'
        print()

        if choice == 'f':
            for p in same_role:
                focus_window(p['pid'])
            print(f"\n  已聚焦 {len(same_role)} 个老进程窗口，新实例退出。")
            sys.exit(1)

        elif choice == 'k':
            kill_processes([p['pid'] for p in same_role])
            time.sleep(1)
            print("  就绪，启动全新实例。")
            sys.exit(0)

        else:
            print("  跳过，直接启动新实例。")
            sys.exit(0)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()