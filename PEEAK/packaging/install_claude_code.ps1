# Installs Claude Code for this Windows user (no admin rights), for the peeak. beta kit.
# Run by the beta installer when its "Install Claude Code" box is ticked, or from Start Menu > peeak. > Install Claude Code.
# It uses Anthropic's own installer, which downloads and runs a script from claude.ai (https://claude.ai/install.ps1)
# and keeps Claude Code updated by itself. If that fails, it tries the Windows Package Manager (winget, Anthropic.ClaudeCode).
# Safe to run again: it does nothing when Claude Code is already installed.
$ErrorActionPreference = "Continue"
Write-Host "peeak. beta: Claude Code" -ForegroundColor Cyan
if (Get-Command claude -ErrorAction SilentlyContinue) {
    Write-Host "Claude Code is already installed:" (& claude --version)
} else {
    Write-Host "This downloads and runs Anthropic's installer script from https://claude.ai/install.ps1 (no admin rights needed)."
    try {
        Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    } catch {
        Write-Host "The claude.ai installer didn't work: $($_.Exception.Message)" -ForegroundColor Yellow
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Write-Host "Trying the Windows Package Manager instead (winget install Anthropic.ClaudeCode) ..."
            winget install --id Anthropic.ClaudeCode -e --accept-package-agreements --accept-source-agreements
        }
    }
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    if (Get-Command claude -ErrorAction SilentlyContinue) {
        Write-Host "Installed:" (& claude --version) -ForegroundColor Green
    } else {
        Write-Host "Claude Code isn't on this PC yet. See https://code.claude.com/docs/en/setup, then run this again." -ForegroundColor Yellow
    }
}
Write-Host ""
Write-Host "Next:" -ForegroundColor Green
Write-Host "  1. Start Menu > peeak. > 'Claude Code in the kit folder' (or the Claude desktop app's Code tab, with the kit folder)."
Write-Host "  2. The first time, sign in in your browser. Claude Code needs a paid Claude plan (Pro, Max, Team or Enterprise) or a Console account."
Write-Host "  3. Say yes to trusting the kit folder, then type:  set up peeak"
Read-Host "Press Enter to close"
