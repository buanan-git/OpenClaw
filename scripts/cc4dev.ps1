# cc4dev.ps1 - Start Claude development instance
# Architecture v1.5 sec 4.3: claude --settings ".claude/settings/{role}.json"
# Anti-clash: MultiLLMSearch/sync/claude_launcher.py detects same-role old processes
param(
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: cc4dev [-Help]"
    Write-Host "Starts Claude development instance (CLAUDE_ROLE=dev)"
    Write-Host ""
    Write-Host "Settings: .claude/settings/dev.json"
    Write-Host "Launcher: MultiLLMSearch/sync/claude_launcher.py (F/K/S old process detection)"
    exit 0
}

$ProjectDir = "D:\OpenClaw\JobsOfAndy"
$SettingsFile = ".claude\settings\dev.json"
$Launcher = "MultiLLMSearch\sync\claude_launcher.py"

Set-Location $ProjectDir

if (-not (Test-Path $SettingsFile)) {
    Write-Error "Settings not found: $ProjectDir\$SettingsFile"
    exit 1
}

# Anti-clash: detect same-role old processes, prompt F/K/S
if (Test-Path $Launcher) {
    python $Launcher --role dev --settings $SettingsFile
    if ($LASTEXITCODE -eq 1) {
        # F mode: focused old process, skip new instance
        exit 0
    }
}

Write-Host "Starting cc4dev (CLAUDE_ROLE=dev)" -ForegroundColor Green
Write-Host "Settings: $SettingsFile" -ForegroundColor Cyan
Write-Host ""
claude --settings $SettingsFile
