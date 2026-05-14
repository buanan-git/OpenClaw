# install_claude_aliases.ps1 - Install cc4qa and cc4dev commands to PowerShell profile
param(
    [switch]$Help,
    [switch]$Uninstall
)

if ($Help) {
    Write-Host "Usage: install_claude_aliases [-Help] [-Uninstall]"
    Write-Host "Installs cc4qa and cc4dev commands to PowerShell profile"
    Write-Host ""
    Write-Host "Options:"
    Write-Host "  -Help       Show this help message"
    Write-Host "  -Uninstall  Remove commands from profile"
    exit 0
}

$ScriptDir = "D:\OpenClaw"
$ProfilePath = $PROFILE.CurrentUserAllHosts

if (-not (Test-Path $ProfilePath)) {
    New-Item -ItemType File -Path $ProfilePath -Force | Out-Null
    Write-Host "Created PowerShell profile: $ProfilePath" -ForegroundColor Green
}

$Cc4QaScript = Join-Path $ScriptDir "cc4qa.ps1"
$Cc4DevScript = Join-Path $ScriptDir "cc4dev.ps1"

if ($Uninstall) {
    # Remove function definitions from profile
    $profileContent = Get-Content $ProfilePath -Raw -ErrorAction SilentlyContinue
    $newContent = $profileContent -replace "(?s)# cc4qa command -.*?# end cc4qa", "" `
                                 -replace "(?s)# cc4dev command -.*?# end cc4dev", ""

    Set-Content -Path $ProfilePath -Value $newContent.Trim()
    Write-Host "Removed cc4qa and cc4dev commands from profile" -ForegroundColor Yellow
    Write-Host "Please restart PowerShell for changes to take effect" -ForegroundColor Cyan
    exit 0
}

# Define functions to add to profile
$functions = @"
# cc4qa command - Claude testing instance with same environment as current instance
function cc4qa {
    param([switch]`$Help)
    & "$Cc4QaScript" @PSBoundParameters
}

# cc4dev command - Claude development instance with memory shared with cc4feishu (WSL)
function cc4dev {
    param([switch]`$Help)
    & "$Cc4DevScript" @PSBoundParameters
}

# Set alias for backward compatibility
Set-Alias -Name cc4qa-alias -Value cc4qa -Scope Global -Force 2>`$null
Set-Alias -Name cc4dev-alias -Value cc4dev -Scope Global -Force 2>`$null
"@

# Check if functions already exist
$profileContent = Get-Content $ProfilePath -Raw -ErrorAction SilentlyContinue
if ($profileContent -match "# cc4qa command") {
    Write-Host "Commands already installed in profile" -ForegroundColor Yellow
    Write-Host "Use -Uninstall to remove them first" -ForegroundColor Cyan
    exit 1
}

# Add functions to profile
Add-Content -Path $ProfilePath -Value "`n$functions"
Write-Host "Installed cc4qa and cc4dev commands to PowerShell profile" -ForegroundColor Green
Write-Host "Profile location: $ProfilePath" -ForegroundColor Cyan
Write-Host ""
Write-Host "Usage:" -ForegroundColor White
Write-Host "  cc4qa      - Start Claude testing instance" -ForegroundColor Gray
Write-Host "  cc4dev     - Start Claude development instance" -ForegroundColor Gray
Write-Host "  cc4qa -Help - Show help" -ForegroundColor Gray
Write-Host "  cc4dev -Help - Show help" -ForegroundColor Gray
Write-Host ""
Write-Host "Please restart PowerShell or run: . `$PROFILE" -ForegroundColor Yellow
Write-Host "to load the new commands" -ForegroundColor Yellow