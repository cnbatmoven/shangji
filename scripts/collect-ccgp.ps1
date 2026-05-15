param(
    [int]$Pages = 1,
    [int]$Limit = 50,
    [string]$ApiBaseUrl = $(if ($env:API_BASE_URL) { $env:API_BASE_URL } else { "http://127.0.0.1:8020/api/v1" }),
    [string]$ApiToken = $(if ($env:INTERNAL_API_TOKEN) { $env:INTERNAL_API_TOKEN } elseif ($env:API_TOKEN) { $env:API_TOKEN } elseif ($env:SECURITY_OPERATOR_API_KEY) { $env:SECURITY_OPERATOR_API_KEY } else { "" }),
    [string]$Categories = "cggg/zygg/gkzb,cggg/dfgg/gkzb"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    $Python = "python"
}
if ($ApiToken) {
    $env:INTERNAL_API_TOKEN = $ApiToken
}

Push-Location (Join-Path $RepoRoot "collector")
try {
    & $Python -m collector.runner `
        --source ccgp `
        --pages $Pages `
        --limit $Limit `
        --api-base-url $ApiBaseUrl `
        --categories $Categories `
        --ingest
}
finally {
    Pop-Location
}
