# Gets the programs the editing tools and peeak.'s previews need, with the Windows Package Manager (winget):
# Python 3.12 (for this user), FFmpeg and the Python packages. Run by the beta installer when its
# "Get the programs the tools need" box is ticked; safe to run again (it skips what is already there).
# CapCut is not installed here: get it from capcut.com.
$ErrorActionPreference = "Continue"
Write-Host "peeak. beta: getting the programs the tools need" -ForegroundColor Cyan
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "The Windows Package Manager (winget) isn't on this PC. Install 'App Installer' from the Microsoft Store, then run this again:" -ForegroundColor Yellow
    Write-Host "  $PSCommandPath"
    if (-not $env:PEEAK_NO_PAUSE) { Read-Host "Press Enter to close" }
    exit 1
}
$py = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Installing Python 3.12 ..."
    winget install --source winget --id Python.Python.3.12 -e --scope user --silent --accept-package-agreements --accept-source-agreements
} else { Write-Host "Python 3.12: already here" }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "Installing FFmpeg ..."
    winget install --source winget --id Gyan.FFmpeg -e --silent --accept-package-agreements --accept-source-agreements
} else { Write-Host "FFmpeg: already here" }
if (-not (Get-Command gh -ErrorAction SilentlyContinue) -and -not (Test-Path "$env:ProgramFiles\GitHub CLI\gh.exe")) {
    Write-Host "Installing GitHub CLI (peeak.'s updates come from the kit's private GitHub releases, with your own sign-in) ..."
    winget install --source winget --id GitHub.cli -e --silent --accept-package-agreements --accept-source-agreements
} else { Write-Host "GitHub CLI: already here" }
if (Test-Path $py) {
    Write-Host "Installing the Python packages ..."
    & $py -m pip install --user --upgrade pip
    & $py -m pip install --user numpy opencv-python-headless pillow pypdf "av==15.1.0" faster-whisper
} else {
    Write-Host "Python 3.12 didn't install, so the packages were skipped. Run this again after installing it." -ForegroundColor Yellow
}
Write-Host ""
$cc = if (Get-Command claude -ErrorAction SilentlyContinue) { "Claude Code is installed." } else { "Claude Code: Start Menu > peeak. > Install Claude Code." }
Write-Host "Done. Still needed by hand: CapCut (capcut.com). $cc Then Start Menu > peeak. > 'Claude Code in the kit folder' and type: set up peeak" -ForegroundColor Green
if (-not $env:PEEAK_NO_PAUSE) { Read-Host "Press Enter to close" }
