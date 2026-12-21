# Build the Windows app: PyInstaller exe, then the Inno Setup installer.
# Run on Windows from the repo root:
#   powershell -ExecutionPolicy Bypass -File packaging\build-exe.ps1 -Version 0.2.0
# Requires: Python with requirements.txt + pyinstaller, and Inno Setup 6 (winget install --id JRSoftware.InnoSetup -e).
param([string]$Version = "0.0.0-dev")
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# 1. Standalone exe (dist\hyperx-alpha2-lightsout.exe).
python -m PyInstaller --noconfirm hyperx-alpha2-gui.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# 2. Installer (dist\hyperx-alpha2-lightsout-<version>-setup.exe).
$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) { $iscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe" }
if (-not (Test-Path $iscc)) {
  throw "Inno Setup 6 not found. Install it with 'winget install --id JRSoftware.InnoSetup -e' (or 'choco install innosetup' from an admin shell), or from https://jrsoftware.org/isdl.php, then run this again. The exe is already built in dist\."
}
& $iscc "/DAppVersion=$Version" "packaging\windows\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

Get-ChildItem dist -Filter "*-setup.exe" | ForEach-Object { Write-Output "Built $($_.FullName)" }
