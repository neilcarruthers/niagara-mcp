# Registers (or removes) the always-on poller as a Windows scheduled task.
# It starts at logon, runs without a window, and restarts a minute after any failure.
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1 -Remove
# With several stations in config.yaml, register one task per station:
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1 -Station plant
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1 -All
param([switch]$Remove, [string]$Station = "", [switch]$All)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$python = Join-Path $root ".venv\Scripts\python.exe"

if ($All) {
    if (-not (Test-Path $python)) { throw "Run setup.bat first: $python not found." }
    $names = & $python -c "import sys; sys.path.insert(0, r'$root'); from niagara_mcp.config import station_names; print('\n'.join(station_names()))"
    foreach ($n in $names) {
        $stationArg = if ($n -eq "default") { "" } else { $n }
        if ($Remove) { & $PSCommandPath -Remove -Station $stationArg } else { & $PSCommandPath -Station $stationArg }
    }
    exit 0
}

$name = if ($Station) { "niagara-mcp poller ($Station)" } else { "niagara-mcp poller" }
$log = if ($Station) { "logs\poller_$Station.log" } else { "logs\poller.log" }

if ($Remove) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "Removed scheduled task '$name'."
    exit 0
}

if (-not (Test-Path $pythonw)) { throw "Run setup.bat first: $pythonw not found." }

$pollerArgs = "`"$(Join-Path $root 'poller.py')`""
if ($Station) { $pollerArgs += " --station $Station" }
$action = New-ScheduledTaskAction -Execute $pythonw -Argument $pollerArgs -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
try {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings `
        -Description "Polls the JACE over BACnet/IP and keeps data\bas.db live for the niagara-bacnet MCP server." -Force | Out-Null
} catch {
    Write-Host "Could not register the task: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Open PowerShell with 'Run as administrator' and run this script again."
    exit 1
}
Start-ScheduledTask -TaskName $name
Write-Host "Scheduled task '$name' is registered and started."
Write-Host "Log: $(Join-Path $root $log)"
Write-Host "Close any run_poller.bat window for the same station first: only one poller can hold its UDP port."
Write-Host "Laptop sleep stops polling. To keep it awake on AC power:  powercfg /change standby-timeout-ac 0"
