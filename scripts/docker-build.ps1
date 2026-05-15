param(
    [ValidateSet("Standard", "LocalCache")]
    [string]$Mode = "Standard",
    [string[]]$Profiles = @("app"),
    [string[]]$Services = @("backend", "frontend"),
    [switch]$NoCache
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command,
        [Parameter(Mandatory = $true)]
        [string]$Name
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

Push-Location $Root
try {
    if ($Mode -eq "LocalCache") {
        $includeCollector = $Profiles -contains "collector" -or $Services -contains "collector"
        Invoke-Checked -Name "Docker local-cache preflight" -Command {
            if ($includeCollector) {
                & "$PSScriptRoot\docker-preflight.ps1" -Mode LocalCache -IncludeCollector
            } else {
                & "$PSScriptRoot\docker-preflight.ps1" -Mode LocalCache
            }
        }
    } else {
        Invoke-Checked -Name "Docker standard preflight" -Command {
            & "$PSScriptRoot\docker-preflight.ps1" -Mode Standard
        }
    }

    $composeArgs = @()
    if ($Mode -eq "LocalCache") {
        $composeArgs += @("-f", "docker-compose.yml", "-f", "docker-compose.local-cache.yml")
    }
    foreach ($profile in $Profiles) {
        $composeArgs += @("--profile", $profile)
    }
    $composeArgs += "build"
    if ($NoCache) {
        $composeArgs += "--no-cache"
    }
    $composeArgs += $Services

    Invoke-Checked -Name "Docker compose build ($Mode)" -Command {
        & docker compose @composeArgs
    }
} finally {
    Pop-Location
}
