# Get all Python, cmd, and PowerShell processes with parent process info
$processes = Get-CimInstance Win32_Process
$targets = @('python.exe', 'cmd.exe', 'powershell.exe', 'chrome.exe')
$filtered = $processes | Where-Object { $targets -contains $_.Name }
$filtered | Select-Object ProcessId, ParentProcessId, Name, @{N='CmdShort';E={
    $c = $_.CommandLine
    if (-not $c) { return '' }
    if ($c.Length -gt 150) { return $c.Substring(0, 130) + '...' }
    return $c
}} | Format-Table -AutoSize -Wrap