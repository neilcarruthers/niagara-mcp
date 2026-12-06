# Registers (or removes) the always-on poller as a Windows scheduled task.
# It starts at logon, runs without a window, and restarts a minute after any failure.
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1
#   powershell -ExecutionPolicy Bypass -File install_poller_task.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = "Stop"
$name = "niagara-mcp poller"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Remove) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "Removed scheduled task '$name'."
    exit 0
}

$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { throw "Run setup.bat first: $pythonw not found." }

$action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$(Join-Path $root 'poller.py')`"" -WorkingDirectory $root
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
Write-Host "Log: $(Join-Path $root 'logs\poller.log')"
Write-Host "Close any run_poller.bat window first: only one poller can hold UDP 47808."
Write-Host "Laptop sleep stops polling. To keep it awake on AC power:  powercfg /change standby-timeout-ac 0"
