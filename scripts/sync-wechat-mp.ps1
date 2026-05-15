param(
    [string]$ConfigFile = $env:WECHAT_MP_CONFIG_FILE,
    [string]$ApiBaseUrl = "",
    [string]$ApiToken = $(
        if (-not [string]::IsNullOrWhiteSpace($env:INTERNAL_API_TOKEN)) { $env:INTERNAL_API_TOKEN }
        elseif (-not [string]::IsNullOrWhiteSpace($env:API_TOKEN)) { $env:API_TOKEN }
        elseif (-not [string]::IsNullOrWhiteSpace($env:SECURITY_ADMIN_API_KEY)) { $env:SECURITY_ADMIN_API_KEY }
        else { "" }
    )
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($ConfigFile)) {
    $ConfigFile = "config\wechat-mp-sources.json"
}

$argsList = @("scripts\sync-wechat-mp.py", "--config", $ConfigFile)
if (-not [string]::IsNullOrWhiteSpace($ApiBaseUrl)) {
    $argsList += @("--api-base-url", $ApiBaseUrl)
}

if (-not [string]::IsNullOrWhiteSpace($ApiToken)) {
    $env:INTERNAL_API_TOKEN = $ApiToken
}

python @argsList
