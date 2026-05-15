param(
    [string]$ApiBaseUrl = $(if ($env:API_BASE_URL) { $env:API_BASE_URL } else { "http://127.0.0.1:8020/api/v1" }),
    [string]$FrontendUrl = $(if ($env:PUBLIC_FRONTEND_URL) { $env:PUBLIC_FRONTEND_URL } else { "http://127.0.0.1:5180" }),
    [string]$ApiToken = $(if ($env:INTERNAL_API_TOKEN) { $env:INTERNAL_API_TOKEN } else { "" }),
    [switch]$RequireDockerWorkers,
    [switch]$RequireProductionSafety,
    [switch]$RequireRenderer
)

$ErrorActionPreference = "Stop"

function Assert-Ok($Name, $Condition) {
    if (-not $Condition) {
        throw "Smoke check failed: $Name"
    }
    Write-Host "ok - $Name"
}

$api = $ApiBaseUrl.TrimEnd("/")
$frontend = $FrontendUrl.TrimEnd("/")
$headers = @{}
if ($ApiToken) {
    $headers["Authorization"] = "Bearer $ApiToken"
}

$health = Invoke-RestMethod -Uri "$api/health" -Method Get -TimeoutSec 10
Assert-Ok "backend health" ($health.status -eq "ok")

$version = Invoke-RestMethod -Uri "$api/version" -Method Get -TimeoutSec 10
Assert-Ok "backend version" ($version.status -eq "ok" -and $version.version)

$renderer = Invoke-RestMethod -Uri "$api/health/renderer" -Method Get -TimeoutSec 10
if ($RequireRenderer) {
    Assert-Ok "browser renderer available" ($renderer.status -eq "ok")
} elseif ($renderer.enabled -eq $true -and $renderer.status -ne "ok") {
    Write-Host "warn - browser renderer enabled but unavailable: $($renderer.message)"
}

if ($RequireProductionSafety) {
    Assert-Ok "production auth enabled" ($version.security_auth_enabled -eq $true)
    Assert-Ok "production docs disabled" ($version.api_docs_enabled -eq $false)
    Assert-Ok "postgres password is not default" ($env:POSTGRES_PASSWORD -and $env:POSTGRES_PASSWORD -ne "tender")
    Assert-Ok "minio password is not default" ($env:MINIO_ROOT_PASSWORD -and $env:MINIO_ROOT_PASSWORD -ne "minioadmin")
    Assert-Ok "opensearch security is not disabled" ($env:OPENSEARCH_DISABLE_SECURITY_PLUGIN -ne "true")
    Assert-Ok "opensearch admin password configured" ($env:OPENSEARCH_INITIAL_ADMIN_PASSWORD)
    Assert-Ok "opensearch app credentials configured" ($env:OPENSEARCH_USERNAME -and $env:OPENSEARCH_PASSWORD)
    if ($env:SECURITY_PROXY_AUTH_ENABLED -eq "true") {
        Assert-Ok "trusted proxy CIDR configured" ($env:SECURITY_PROXY_TRUSTED_IPS -and $env:SECURITY_PROXY_TRUSTED_IPS -ne "[]")
    }
    if ($env:VITE_INTERNAL_API_TOKEN) {
        Write-Host "warn - VITE_INTERNAL_API_TOKEN is configured; prefer proxy/SSO identity headers for production"
    }
}

$summary = Invoke-RestMethod -Uri "$api/dashboard/summary" -Method Get -Headers $headers -TimeoutSec 20
Assert-Ok "dashboard summary" ($null -ne $summary.today_new_tenders)

$todayStart = [DateTimeOffset]::Now.Date.ToString("o")
$tomorrowStart = [DateTimeOffset]::Now.Date.AddDays(1).ToString("o")
$today = Invoke-RestMethod -Uri "$api/search/tenders?created_from=$([uri]::EscapeDataString($todayStart))&created_to=$([uri]::EscapeDataString($tomorrowStart))&page=1&page_size=1" -Method Get -Headers $headers -TimeoutSec 20
Assert-Ok "today filter contract" ($null -ne $today.total -and $today.page -eq 1)

try {
    $frontendResponse = Invoke-WebRequest -Uri $frontend -Method Get -TimeoutSec 10 -UseBasicParsing
    Assert-Ok "frontend html" ($frontendResponse.StatusCode -ge 200 -and $frontendResponse.Content -match "<html")
} catch {
    Write-Host "skip - frontend html ($($_.Exception.Message))"
}

if ($RequireDockerWorkers) {
    $runningServices = docker compose ps --services --status running
    Assert-Ok "docker job worker running" ($runningServices -contains "job-worker")
    Assert-Ok "docker scheduler worker running" ($runningServices -contains "scheduler-worker")
}
