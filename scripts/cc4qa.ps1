# cc4qa.ps1 - Start Claude QA/testing instance
# Architecture v1.5 sec 4.3: claude --settings ".claude/settings/{role}.json"
# Anti-clash: MultiLLMSearch/sync/claude_launcher.py detects same-role old processes
param(
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: cc4qa [-Help]"
    Write-Host "Starts Claude testing instance (CLAUDE_ROLE=qa)"
    Write-Host ""
    Write-Host "Settings: .claude/settings/qa.json"
    Write-Host "Launcher: MultiLLMSearch/sync/claude_launcher.py (F/K/S old process detection)"
    exit 0
}

$ProjectDir = "D:\OpenClaw\JobsOfAndy"
$SettingsFile = ".claude\settings\qa.json"
$Launcher = "MultiLLMSearch\sync\claude_launcher.py"

Set-Location $ProjectDir

if (-not (Test-Path $SettingsFile)) {
    Write-Error "Settings not found: $ProjectDir\$SettingsFile"
    exit 1
}

# Anti-clash: detect same-role old processes, prompt F/K/S
if (Test-Path $Launcher) {
    python $Launcher --role qa --settings $SettingsFile
    if ($LASTEXITCODE -eq 1) {
        # F mode: focused old process, skip new instance
        exit 0
    }
}

Write-Host "Starting cc4qa (CLAUDE_ROLE=qa)" -ForegroundColor Green
Write-Host "Settings: $SettingsFile" -ForegroundColor Cyan
Write-Host ""
claude --settings $SettingsFile
