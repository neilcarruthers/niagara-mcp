# Registers (or removes) a weekly Windows scheduled task that writes the building health
# report for every station to reports\<station>\<date>.md.
#   powershell -ExecutionPolicy Bypass -File install_report_task.ps1
#   powershell -ExecutionPolicy Bypass -File install_report_task.ps1 -Day Monday -Time 07:00
#   powershell -ExecutionPolicy Bypass -File install_report_task.ps1 -Remove
param([switch]$Remove, [string]$Day = "Monday", [string]$Time = "07:00", [int]$Days = 7)
$ErrorActionPreference = "Stop"
$name = "niagara-mcp weekly report"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host "Removed scheduled task '$name'."
    exit 0
}

$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) { throw "Run setup.bat first: $pythonw not found." }

$action = New-ScheduledTaskAction -Execute $pythonw `
    -Argument "`"$(Join-Path $root 'report.py')`" --all --days $Days" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Day -At $Time
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
try {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings `
        -Description "Writes the niagara-mcp building health report for each station." -Force | Out-Null
} catch {
    Write-Host "Could not register the task: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Open PowerShell with 'Run as administrator' and run this script again."
    exit 1
}
Write-Host "Scheduled task '$name' runs every $Day at $Time and writes to $(Join-Path $root 'reports')."
Write-Host "The report covers what the poller stored, so keep the poller running."
