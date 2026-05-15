param(
    [ValidateSet("Standard", "LocalCache")]
    [string]$Mode = "Standard",
    [string[]]$Profiles = @("app"),
    [string[]]$BuildServices = @("backend", "frontend"),
    [string[]]$UpServices = @(),
    [switch]$Production,
    [switch]$NoBuild,
    [switch]$NoSmoke,
    [switch]$NoCache,
    [switch]$RequireProductionSafety,
    [switch]$RequireRenderer,
    [string]$ApiBaseUrl = "",
    [string]$FrontendUrl = "",
    [string]$ApiToken = $(if ($env:INTERNAL_API_TOKEN) { $env:INTERNAL_API_TOKEN } else { "" }),
    [switch]$PlanOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command,
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    Write-Host "== $Name =="
    if ($PlanOnly) {
        return
    }
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

function Get-FrontendDefaultUrl {
    if (-not $Production) {
        return "http://127.0.0.1:5180"
    }
    $port = if ($env:FRONTEND_PORT) { $env:FRONTEND_PORT } else { "80" }
    if ($port -eq "80") {
        return "http://127.0.0.1"
    }
    return "http://127.0.0.1:$port"
}

if ([string]::IsNullOrWhiteSpace($FrontendUrl)) {
    $FrontendUrl = Get-FrontendDefaultUrl
}
if ([string]::IsNullOrWhiteSpace($ApiBaseUrl)) {
    if ($Production) {
        $ApiBaseUrl = "$($FrontendUrl.TrimEnd('/'))/api/v1"
    } else {
        $ApiBaseUrl = "http://127.0.0.1:8010/api/v1"
    }
}

$composeFiles = @()
if ($Mode -eq "LocalCache" -or $Production) {
    $composeFiles += @("-f", "docker-compose.yml")
}
if ($Mode -eq "LocalCache") {
    $composeFiles += @("-f", "docker-compose.local-cache.yml")
}
if ($Production) {
    $composeFiles += @("-f", "docker-compose.prod.yml")
}

$profileArgs = @()
foreach ($profile in $Profiles) {
    $profileArgs += @("--profile", $profile)
}

$composeUpArgs = @()
$composeUpArgs += $composeFiles
$composeUpArgs += $profileArgs
$composeUpArgs += @("up", "-d")
$composeUpArgs += $UpServices

$buildArgs = @("-Mode", $Mode, "-Profiles")
$buildArgs += $Profiles
$buildArgs += @("-Services")
$buildArgs += $BuildServices
if ($NoCache) {
    $buildArgs += "-NoCache"
}

$smokeParams = @{
    ApiBaseUrl = $ApiBaseUrl
    FrontendUrl = $FrontendUrl
    RequireDockerWorkers = $true
}
if ($ApiToken) {
    $smokeParams["ApiToken"] = $ApiToken
}
if ($RequireProductionSafety) {
    $smokeParams["RequireProductionSafety"] = $true
}
if ($RequireRenderer) {
    $smokeParams["RequireRenderer"] = $true
}

Push-Location $Root
try {
    Write-Host "mode=$Mode production=$Production frontend=$FrontendUrl api=$ApiBaseUrl"
    Write-Host "compose args: docker compose $($composeUpArgs -join ' ')"
    if (-not $NoBuild) {
        Write-Host "build args: $PSScriptRoot\docker-build.ps1 $($buildArgs -join ' ')"
        Invoke-Step -Name "Docker build" -Command {
            & "$PSScriptRoot\docker-build.ps1" @buildArgs
        }
    }

    Invoke-Step -Name "Docker compose up" -Command {
        & docker compose @composeUpArgs
    }

    if (-not $NoSmoke) {
        $smokeLogArgs = @("-ApiBaseUrl", $ApiBaseUrl, "-FrontendUrl", $FrontendUrl, "-RequireDockerWorkers")
        if ($ApiToken) {
            $smokeLogArgs += @("-ApiToken", "***")
        }
        if ($RequireProductionSafety) {
            $smokeLogArgs += "-RequireProductionSafety"
        }
        if ($RequireRenderer) {
            $smokeLogArgs += "-RequireRenderer"
        }
        Write-Host "smoke args: $PSScriptRoot\smoke-deploy.ps1 $($smokeLogArgs -join ' ')"
        Invoke-Step -Name "Deployment smoke" -Command {
            & "$PSScriptRoot\smoke-deploy.ps1" @smokeParams
        }
    }
} finally {
    Pop-Location
}
