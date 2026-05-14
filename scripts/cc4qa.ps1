# cc4qa.ps1 - Start Claude testing instance with same environment and memory as current instance
param(
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: cc4qa [-Help]"
    Write-Host "Starts Claude testing instance with same environment variables and memory system as current instance"
    Write-Host ""
    Write-Host "Features:"
    Write-Host "  - Uses same configuration as current Claude instance"
    Write-Host "  - Same environment variables"
    Write-Host "  - Same memory system (C:/Users/buanan/.claude/projects/D--OpenClaw/memory/dev/)"
    Write-Host "  - Testing focus in memory content"
    exit 0
}

$ProjectDir = "D:\OpenClaw\JobsOfAndy"
$ConfigDir = Join-Path $ProjectDir ".claude"
$SettingsFile = Join-Path $ConfigDir "settings\qa.json"
$CurrentConfig = Join-Path $ConfigDir "settings\current.json"
$BackupFile = Join-Path $ConfigDir "settings\qa.json.backup"

# Change to project directory
Set-Location $ProjectDir

# Create copy of current settings if not exists
if (-not (Test-Path $CurrentConfig)) {
    if (Test-Path $SettingsFile) {
        Copy-Item $SettingsFile $CurrentConfig -Force
        Write-Host "Created copy of current settings: $CurrentConfig" -ForegroundColor Yellow
    } else {
        Write-Error "No current settings found: $SettingsFile"
        exit 1
    }
}

# Backup existing settings if exists
if (Test-Path $SettingsFile) {
    $backupTimestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $BackupFile = Join-Path $ConfigDir "settings.qa.backup_$backupTimestamp.json"
    Copy-Item $SettingsFile $BackupFile -Force
    Write-Host "Backed up existing settings to $BackupFile" -ForegroundColor Yellow
}

# Copy current configuration
Copy-Item $CurrentConfig $SettingsFile -Force
Write-Host "Loaded current configuration (cc4qa)" -ForegroundColor Green
Write-Host "Same environment and memory as current instance" -ForegroundColor Cyan
Write-Host "Memory directory: C:/Users/buanan/.claude/projects/D--OpenClaw/memory/dev/" -ForegroundColor Cyan

try {
    # Start Claude
    Write-Host "`nStarting Claude testing instance (cc4qa)..." -ForegroundColor Green
    Write-Host "Same environment and memory as current instance" -ForegroundColor Cyan
    Write-Host "Testing focus defined in memory content" -ForegroundColor Cyan
    Write-Host "Press Ctrl+C to exit and restore settings`n" -ForegroundColor Gray
    claude --settings ".claude\settings\qa.json"
} finally {
    # Restore original settings if backup exists
    if (Test-Path $BackupFile) {
        Copy-Item $BackupFile $SettingsFile -Force
        Remove-Item $BackupFile -Force
        Write-Host "`nRestored original settings from backup" -ForegroundColor Yellow
    }
}