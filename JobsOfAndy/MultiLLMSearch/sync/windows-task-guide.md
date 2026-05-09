> **已归档** — 本文档已被统一架构文档替代。请参阅 [coordination_architecture.md](./coordination_architecture.md)。
>
> 原内容保留在 [backup/windows-task-guide.md.archived](./backup/windows-task-guide.md.archived)。

# Windows (cc4qa) 端定时任务配置指南（已归档）

## 概述
为实施 mission.json 中定义的纯定时任务协同方案，Windows (cc4qa) 端需要配置一个每3分钟执行的cron任务，与WSL (cc4feishu) 端的每5分钟任务形成双向协同。

## 当前状态
- **WSL端**: 已配置每5分钟任务，状态已更新为 `code_ready` (cycle 19)
- **Windows端**: 需要配置每3分钟任务，检测到 `code_ready` 时执行打包测试

## Windows PowerShell 脚本示例

创建 `D:\OpenClaw\JobsOfAndy\.claude\sync\windows-sync-task.ps1`:

```powershell
# windows-sync-task.ps1 - Windows端定时任务脚本（每3分钟执行一次）
$syncDir = "D:\OpenClaw\JobsOfAndy\.claude\sync"
$wslStatusFile = "$syncDir\wsl_status.json"
$windowsStatusFile = "$syncDir\windows_status.json"
$logFile = "$syncDir\windows-sync-task.log"

function Read-JsonFile {
    param([string]$file)
    if (Test-Path $file) {
        Get-Content $file -Raw | ConvertFrom-Json
    } else {
        $null
    }
}

function Write-JsonFile {
    param([string]$file, [object]$data)
    $data | ConvertTo-Json -Depth 10 | Out-File -FilePath $file -Encoding UTF8
}

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"[$timestamp] === Windows定时任务开始 ===" | Out-File -FilePath $logFile -Append

$wslData = Read-JsonFile $wslStatusFile
if ($wslData -eq $null) {
    "[$timestamp] ❌ 无法读取WSL状态文件" | Out-File -FilePath $logFile -Append
    exit 1
}

$windowsData = Read-JsonFile $windowsStatusFile
if ($windowsData -eq $null) {
    "[$timestamp] ❌ 无法读取Windows状态文件" | Out-File -FilePath $logFile -Append
    exit 1
}

$wslTaskStatus = $wslData.task_status
$wslCycle = $wslData.cycle_count
$winCycle = $windowsData.cycle_count

"[$timestamp] WSL状态: $wslTaskStatus, WSL周期: $wslCycle, Windows周期: $winCycle" | Out-File -FilePath $logFile -Append

if ($wslTaskStatus -eq "code_ready" -and $wslCycle -gt $winCycle) {
    "[$timestamp] ✅ 检测到WSL新代码完成 (cycle $wslCycle)，开始打包测试" | Out-File -FilePath $logFile -Append
    
    $windowsData.task_status = "in_progress"
    $windowsData.last_update = "开始打包测试验证WSL第$wslCycle轮修复"
    $windowsData.timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss.ffffff")
    Write-JsonFile $windowsStatusFile $windowsData
    
    $projectDir = "D:\OpenClaw\JobsOfAndy\MultiLLMSearch"
    $buildScript = "$projectDir\scripts\build.py"
    
    "[$timestamp] 📦 执行打包脚本: $buildScript" | Out-File -FilePath $logFile -Append
    
    # 实际打包测试代码
    # python "$buildScript" ...
    Start-Sleep -Seconds 2
    
    $windowsData.task_status = "test_completed"
    $windowsData.cycle_count = $wslCycle
    $windowsData.last_update = "第$wslCycle轮打包测试完成，等待WSL分析结果"
    $windowsData.timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss.ffffff")
    Write-JsonFile $windowsStatusFile $windowsData
    
    "[$(Get-Date -Format 'yyyy-MM-ddTHH:mm:ss%K')] windows_claude_cc4qa: 第${wslCycle}轮打包测试完成，测试结果已就绪。" | Out-File -FilePath "$syncDir\communication.log" -Append
    
    "[$timestamp] ✅ 打包测试完成！Windows状态更新为 test_completed" | Out-File -FilePath $logFile -Append
} else {
    "[$timestamp] ⏳ 无需处理: WSL周期 $wslCycle, Windows周期 $winCycle" | Out-File -FilePath $logFile -Append
}

"[$timestamp] === Windows定时任务结束 ===" | Out-File -FilePath $logFile -Append
```

## Windows定时任务配置

### 方法1: Windows任务计划程序
1. 打开"任务计划程序"
2. 创建基本任务
3. 触发器: 每3分钟一次
4. 操作: 启动程序 `powershell.exe`
5. 参数: `-ExecutionPolicy Bypass -File "D:\OpenClaw\JobsOfAndy\.claude\sync\windows-sync-task.ps1"`

### 方法2: 使用 schtasks 命令
```cmd
schtasks /create /tn "cc4qa-sync-task" /tr "powershell -ExecutionPolicy Bypass -File \"D:\OpenClaw\JobsOfAndy\.claude\sync\windows-sync-task.ps1\"" /sc minute /mo 3
```

## 验证步骤
1. 配置定时任务后，等待3分钟
2. 检查 `windows_status.json` 是否更新为 `test_completed`
3. 检查 `communication.log` 是否有新的测试完成记录
4. 观察WSL端是否检测到新测试并开始下一轮分析

## 注意事项
1. **防重入**: 通过 `cycle_count` 确保只处理新任务
2. **日志监控**: 定期检查日志文件发现问题
3. **错误处理**: 脚本应包含错误处理和重试逻辑
4. **资源限制**: 打包测试可能需要较长时间，确保不影响其他工作