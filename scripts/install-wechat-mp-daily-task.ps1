param(
    [string]$TaskName = "TenderPlatform-WeChatMpDailySync",
    [string]$At = "08:00",
    [string]$ConfigFile = "config\wechat-mp-sources.json"
)

$ErrorActionPreference = "Stop"

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$scriptPath = Join-Path $root "scripts\sync-wechat-mp.ps1"
$configPath = Join-Path $root $ConfigFile

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -ConfigFile `"$configPath`"" `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Daily sync configured WeChat official account articles into Tender Platform" `
    -Force

Write-Host "Installed daily task '$TaskName' at $At with config $configPath"
