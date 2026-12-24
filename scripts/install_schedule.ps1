param(
  [int]$IntervalHours = 3,
  [string]$Proxy = "http://127.0.0.1:7897",
  [string]$TaskName = "BananaPaiRadar3h",
  [switch]$Remove
)

if ($Remove) {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "[OK] Removed scheduled task: $TaskName"
  exit 0
}

$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py -or $py -like "*WindowsApps*") {
  $py = "C:\Users\$env:USERNAME\AppData\Local\Programs\Python\Python312\python.exe"
}
$script = Join-Path $PSScriptRoot "watch_radar.py"
$argStr = "`"$script`" --once --no-prompt --origin `"反重力 · bananapai-radar`" --interval-hours $IntervalHours"
if ($Proxy) { $argStr += " --proxy `"$Proxy`"" }

$action = New-ScheduledTaskAction -Execute $py -Argument $argStr
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours $IntervalHours)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Description "Every ${IntervalHours}h tech leader & viral topic patrol to Feishu" -Force | Out-Null
Write-Host "[OK] Registered Windows Scheduled Task: $TaskName (every ${IntervalHours}h)"
Write-Host "     Python: $py"
Write-Host "     Remove anytime with: .\install_schedule.ps1 -Remove"
