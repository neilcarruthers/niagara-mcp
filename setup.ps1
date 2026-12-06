# niagara-mcp setup: creates the virtual environment, installs pinned packages,
# creates config.yaml from the example, and runs the offline checks.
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

New-Item -ItemType Directory -Force data, logs | Out-Null
if (-not (Test-Path "config.yaml")) {
    Copy-Item config.example.yaml config.yaml
    Write-Host ""
    Write-Host "Created config.yaml. Open it and set jace_address and jace_device_instance." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Running offline checks ..."
& $py tests\unit_checks.py | Select-Object -Last 1
Write-Host ""
Write-Host "Setup finished. Next: edit config.yaml, then run"
Write-Host "  .venv\Scripts\python.exe bacnet_client.py whois"
