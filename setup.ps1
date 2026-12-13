# niagara-mcp setup: creates the virtual environment, installs pinned packages,
# installs this folder as an editable package, creates config.yaml from the example, and runs the offline checks.
#   powershell -ExecutionPolicy Bypass -File setup.ps1 [-Python C:\Python314\python.exe]
param([string]$Python = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not $Python) {
    if (Test-Path "C:\Python314\python.exe") { $Python = "C:\Python314\python.exe" }
    elseif (Get-Command py -ErrorAction SilentlyContinue) { $Python = "py" }
    else { $Python = "python" }
}
Write-Host "Using Python: $Python"
& $Python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.11 or newer is required." }

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment in .venv ..."
    & $Python -m venv .venv
}
$py = Join-Path $root ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet
Write-Host "Installing packages (a few minutes the first time) ..."
& $py -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed. Check the internet connection and try again." }
# Editable install of this folder: adds the niagara-mcp commands to .venv. The pinned packages are already in.
& $py -m pip install -e . --no-deps --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install -e . failed. Check the internet connection and try again." }

New-Item -ItemType Directory -Force data, logs | Out-Null

Write-Host ""
Write-Host "Running offline checks ..."
& $py tests\unit_checks.py | Select-Object -Last 1
Write-Host ""
if (-not (Test-Path "config.yaml")) {
    # Finds the JACE, writes config.yaml, offers to add the server to Claude Desktop, then runs doctor.
    & $py niagara_setup.py init
} else {
    Write-Host "config.yaml already exists; checking it. (Run '.venv\Scripts\python.exe niagara_setup.py init' to start over.)"
    & $py niagara_setup.py doctor
}
Write-Host ""
Write-Host "Run doctor.bat any time to check the setup again."
