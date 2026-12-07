# Registers two Windows scheduled tasks:
#   FilmsPipeline  - runs one pipeline tick every 15 minutes
#   FilmsDashboard - starts the dashboard when you log in (http://localhost:8080)
# Run once from PowerShell inside the Films folder:
#   powershell -ExecutionPolicy Bypass -File scripts\install_task.ps1
$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"   # pythonw = no console window popping up
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3)

$tick = New-ScheduledTaskAction -Execute $pythonw -Argument "-m pipeline.runner" -WorkingDirectory $root
$every = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName "FilmsPipeline" -Action $tick -Trigger $every -Settings $settings -Force | Out-Null

$dash = New-ScheduledTaskAction -Execute $pythonw -Argument "-m dashboard.app" -WorkingDirectory $root
$logon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$dashSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 365)
Register-ScheduledTask -TaskName "FilmsDashboard" -Action $dash -Trigger $logon -Settings $dashSettings -Force | Out-Null
Start-ScheduledTask -TaskName "FilmsDashboard"

Write-Host "Done. Pipeline runs every 15 minutes; dashboard at http://localhost:8080"
