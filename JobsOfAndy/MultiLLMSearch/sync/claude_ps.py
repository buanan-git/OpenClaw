"""
Claude process viewer — list all claude.exe instances with current process and lock holder marked.

Usage:
  python MultiLLMSearch/sync/claude_ps.py       # summary
  python MultiLLMSearch/sync/claude_ps.py -v    # verbose (show cmdline)
"""
import os
import json
import subprocess
import sys
import io

# Fix encoding for Windows cmd.exe (GBK)
if sys.stdout and sys.stdout.encoding and sys.stdout.encoding.upper() in ('GBK', 'CP936'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
if sys.stderr and sys.stderr.encoding and sys.stderr.encoding.upper() in ('GBK', 'CP936'):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

LOCK_FILE = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'scheduled_tasks.lock'))

PS_QUERY = (
    "Get-CimInstance Win32_Process -Filter \"name='claude.exe'\" "
    "| Select-Object ProcessId, CommandLine, WorkingSetSize "
    "| ConvertTo-Json"
)

def get_claude_processes():
    """Get all claude.exe processes via WMI (encoding-safe)"""
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-Command', PS_QUERY],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=10,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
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
        cmd = item.get('CommandLine') or ''
        mem = item.get('WorkingSetSize') or 0
        if pid:
            procs.append({
                'pid': int(pid),
                'cmdline': cmd,
                'mem_bytes': int(mem),
            })
    return procs

def get_lock_holder():
    """Read lock file info"""
    try:
        with open(LOCK_FILE, 'r') as f:
            data = json.load(f)
        from datetime import datetime
        ts = data.get('acquiredAt', 0) / 1000
        return {
            'session_id': data.get('sessionId', ''),
            'pid': data.get('pid', 0),
            'acquired_at': datetime.fromtimestamp(ts).strftime('%H:%M:%S'),
        }
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None

def main():
    current_pid = os.getpid()
    processes = get_claude_processes()
    lock = get_lock_holder()
    role = os.environ.get('CLAUDE_ROLE', '?')

    print('=' * 60)
    print(f'  Claude processes (this instance: {role}, PID: {current_pid})')
    print('=' * 60)

    if not processes:
        print('  (no claude.exe processes found)')
    else:
        for p in processes:
            pid = p['pid']
            mem_kb = p['mem_bytes'] // 1024
            mem_str = f'{mem_kb:,} K' if mem_kb else '?'

            tags = []
            if pid == current_pid:
                tags.append('<<< CURRENT')
            if lock and pid == lock['pid']:
                tags.append('[LOCK]')

            tag_str = ' ' + ' '.join(tags) if tags else ''
            print(f'  PID {pid:>6}{tag_str}  {mem_str}')

            if '-v' in sys.argv and p['cmdline']:
                print(f'          {p["cmdline"][:120]}')

    if lock:
        owned = lock['pid'] in [p['pid'] for p in processes]
        status = '(alive)' if owned else '(DEAD - stale lock!)'
        print(f'\n  Lock holder: PID {lock["pid"]} since {lock["acquired_at"]} {status}')
        if not owned:
            print(f'  [!] Stale lock file! Run: rm -f .claude/scheduled_tasks.lock')

    print()
    print('=' * 60)

if __name__ == '__main__':
    main()