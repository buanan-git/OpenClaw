# cc4dev.ps1 - Start Claude development instance with memory shared with cc4feishu (WSL)
param(
    [switch]$Help
)

if ($Help) {
    Write-Host "Usage: cc4dev [-Help]"
    Write-Host "Starts Claude development instance with memory shared with cc4feishu (WSL)"
    Write-Host ""
    Write-Host "Features:"
    Write-Host "  - Shared memory system with WSL cc4feishu instance"
    Write-Host "  - Development role configuration"
    Write-Host "  - Memory directory: .claude/memory/dev/"
    exit 0
}

$ProjectDir = "D:\OpenClaw\JobsOfAndy"
$ConfigDir = Join-Path $ProjectDir ".claude"
$SettingsFile = Join-Path $ConfigDir "settings\dev.json"
$DevConfig = Join-Path $ConfigDir "settings.shared_dev.json"
$BackupFile = Join-Path $ConfigDir "settings\dev.json.backup"

# Change to project directory
Set-Location $ProjectDir

# Backup existing settings if exists
if (Test-Path $SettingsFile) {
    $backupTimestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $BackupFile = Join-Path $ConfigDir "settings.dev.backup_$backupTimestamp.json"
    Copy-Item $SettingsFile $BackupFile -Force
    Write-Host "Backed up existing settings to $BackupFile" -ForegroundColor Yellow
}

# Copy dev configuration
if (Test-Path $DevConfig) {
    Copy-Item $DevConfig $SettingsFile -Force
    Write-Host "Loaded development configuration (cc4dev)" -ForegroundColor Green
    Write-Host "CLAUDE_ROLE: dev" -ForegroundColor Cyan
    Write-Host "Memory directory: .claude/memory/dev" -ForegroundColor Cyan
    Write-Host "Shared with cc4feishu WSL instance" -ForegroundColor Cyan
} else {
    Write-Error "Development configuration not found: $DevConfig"
    exit 1
}

try {
    # Start Claude
    Write-Host "`nStarting Claude development instance (cc4dev)..." -ForegroundColor Green
    Write-Host "Memory shared with cc4feishu (WSL)" -ForegroundColor Cyan
    Write-Host "Press Ctrl+C to exit and restore settings`n" -ForegroundColor Gray
    claude --settings ".claude\settings\dev.json"
} finally {
    # Restore original settings if backup exists
    if (Test-Path $BackupFile) {
        Copy-Item $BackupFile $SettingsFile -Force
        Remove-Item $BackupFile -Force
        Write-Host "`nRestored original settings from backup" -ForegroundColor Yellow
    }
}