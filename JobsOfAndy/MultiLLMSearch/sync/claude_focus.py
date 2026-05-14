"""
Claude 进程窗口聚焦工具 — 将指定 PID 的 Claude 窗口带到前台。

用法:
  python MultiLLMSearch/sync/claude_focus.py           # 交互式选择要聚焦的进程
  python MultiLLMSearch/sync/claude_focus.py <PID>     # 直接聚焦指定 PID 的窗口
"""
import sys
import subprocess
import json
import os

PS_SCRIPT = r'''
param([int]$TargetPid)
$sig = @'
[DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hWnd, int nCmdShow);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
[DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, System.Text.StringBuilder text, int count);
[DllImport("user32.dll")] public static extern bool EnumWindows(System.EnumWindowsProc enumProc, int lParam);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out int lpdwProcessId);
'@
$type = Add-Type -MemberDefinition $sig -Name "Win32Window" -Namespace Win32Functions -PassThru

$found = $false
$callback = {
  param($hWnd, $param)
  $pid = 0
  [Win32Functions.Win32Window]::GetWindowThreadProcessId($hWnd, [ref]$pid) | Out-Null
  if ($pid -eq $TargetPid) {
    $sb = New-Object System.Text.StringBuilder 512
    [Win32Functions.Win32Window]::GetWindowText($hWnd, $sb, 512) | Out-Null
    $title = $sb.ToString()
    if ($title -ne "") {
      [Win32Functions.Win32Window]::ShowWindowAsync($hWnd, 5) | Out-Null  # SW_SHOW
      [Win32Functions.Win32Window]::SetForegroundWindow($hWnd) | Out-Null
      Write-Host "Focused: PID $TargetPid - `"$title`""
      return $false  # stop enumeration
    }
  }
  return $true
}

$gc = [System.Runtime.InteropServices.GCHandle]::Alloc($callback)
try {
  [Win32Functions.Win32Window]::EnumWindows($callback, 0) | Out-Null
} finally {
  $gc.Free()
}
'''

def focus_pid(target_pid):
    """通过 PowerShell 调用 Win32 API 将窗口带到前台"""
    result = subprocess.run(
        ['powershell', '-NoProfile', '-Command', PS_SCRIPT, '-TargetPid', str(target_pid)],
        capture_output=True, text=True, timeout=10
    )
    return result.stdout.strip()

def get_claude_processes():
    """获取所有 claude.exe 进程"""
    try:
        output = subprocess.check_output(
            'tasklist /V /FO CSV | findstr /I "claude.exe"',
            shell=True, text=True, encoding='cp936', stderr=subprocess.DEVNULL
        )
    except subprocess.CalledProcessError:
        return []

    import csv, io
    reader = csv.DictReader(io.StringIO(output))
    procs = []
    for row in reader:
        try:
            pid = int(row.get('PID', 0))
        except ValueError:
            continue
        procs.append({
            'pid': pid,
            'title': row.get('窗口标题', row.get('Window Title', '')),
            'mem': row.get('内存使用', row.get('Mem Usage', '')),
        })
    return procs

def main():
    current_pid = os.getpid()
    procs = get_claude_processes()

    if len(sys.argv) > 1:
        try:
            target = int(sys.argv[1])
            if target not in [p['pid'] for p in procs]:
                print(f"PID {target} 不是当前运行的 Claude 进程")
                return
            result = focus_pid(target)
            print(result or "窗口已聚焦（但可能最小化到系统托盘）")
        except ValueError:
            print("用法: python MultiLLMSearch/sync/claude_focus.py <PID>")
        return

    # 交互式模式
    print("Claude 进程列表 (除当前实例外):")
    print(f"{'#':>3}  {'PID':>6}  {'内存':>8}  窗口标题")
    print("-" * 70)
    choices = []
    for i, p in enumerate(procs, 1):
        cur = "  <<< 当前" if p['pid'] == current_pid else ""
        title = p.get('title', '') or '(无标题)'
        print(f"{i:>3}. {p['pid']:>6}  {p['mem']:>8}  {title}{cur}")
        choices.append(p['pid'])

    print()

    # 如果只有一个当前进程，提示无其他进程
    other = [p for p in procs if p['pid'] != current_pid]
    if not other:
        print("没有其他 Claude 进程，无需聚焦")
        return

    target = None
    if len(other) == 1:
        target = other[0]['pid']
        print(f"只有一个其他进程: PID {target}")
    else:
        try:
            sel = input("选择要聚焦的进程编号 (输入 # 号): ").strip()
            idx = int(sel) - 1
            if 0 <= idx < len(procs):
                target = procs[idx]['pid']
        except (ValueError, IndexError, EOFError):
            pass

    if target:
        result = focus_pid(target)
        print(result or "已执行")

if __name__ == '__main__':
    main()