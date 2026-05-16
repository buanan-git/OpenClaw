# cc4dev2.ps1 - Start Claude development instance #2 (parallel-isolated from cc4dev/cc4qa)
# Architecture v1.5 sec 4.3: claude --settings ".claude/settings/{role}.json"
# Anti-clash: launcher detects same-role old processes only — dev2 settings file makes it
# disjoint from dev (cc4dev) and qa (cc4qa), so all three can coexist.
param(
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: cc4dev2 [-Help]"
    Write-Host "Starts a second Claude development instance (CLAUDE_ROLE=dev2)"
    Write-Host ""
    Write-Host "Settings: .claude/settings/dev2.json"
    Write-Host "Launcher: MultiLLMSearch/sync/claude_launcher.py (F/K/S old process detection, role=dev2)"
    Write-Host "Isolation: parallel to cc4dev — does not share dev/qa token state machine"
    exit 0
}

$ProjectDir = "D:\OpenClaw\JobsOfAndy"
$SettingsFile = ".claude\settings\dev2.json"
$Launcher = "MultiLLMSearch\sync\claude_launcher.py"

Set-Location $ProjectDir

if (-not (Test-Path $SettingsFile)) {
    Write-Error "Settings not found: $ProjectDir\$SettingsFile"
    exit 1
}

# Anti-clash: detect same-role old processes, prompt F/K/S
if (Test-Path $Launcher) {
    python $Launcher --role dev2 --settings $SettingsFile
    if ($LASTEXITCODE -eq 1) {
        # F mode: focused old process, skip new instance
        exit 0
    }
}

Write-Host "Starting cc4dev2 (CLAUDE_ROLE=dev2)" -ForegroundColor Green
Write-Host "Settings: $SettingsFile" -ForegroundColor Cyan
Write-Host ""
claude --settings $SettingsFile
