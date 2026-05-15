param(
    [ValidateSet("Standard", "LocalCache")]
    [string]$Mode = "Standard",
    [switch]$IncludeCollector,
    [switch]$CheckRegistry,
    [switch]$StrictRegistry
)

$ErrorActionPreference = "Stop"

function Get-Setting {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Name,
        [Parameter(Mandatory = $true)]
        [string]$DefaultValue
    )

    $value = [Environment]::GetEnvironmentVariable($Name)
    if ([string]::IsNullOrWhiteSpace($value)) {
        return $DefaultValue
    }
    return $value
}

function Test-LocalImage {
    param([Parameter(Mandatory = $true)][string]$Image)
    try {
        docker image inspect $Image *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

function Assert-LocalImage {
    param([Parameter(Mandatory = $true)][string]$Image)
    if (-not (Test-LocalImage $Image)) {
        throw "Missing local Docker image: $Image"
    }
    Write-Host "ok - local image $Image"
}

function Test-RegistryImage {
    param([Parameter(Mandatory = $true)][string]$Image)
    try {
        docker manifest inspect $Image *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

docker version *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running or not available on PATH"
}
Write-Host "ok - docker available"

docker compose version *> $null
if ($LASTEXITCODE -ne 0) {
    throw "docker compose is not available"
}
Write-Host "ok - docker compose available"

$runtimeImages = @(
    (Get-Setting "POSTGRES_IMAGE" "postgres:16-alpine"),
    (Get-Setting "REDIS_IMAGE" "redis:7-alpine"),
    (Get-Setting "OPENSEARCH_IMAGE" "opensearchproject/opensearch:2.15.0"),
    (Get-Setting "MINIO_IMAGE" "minio/minio:RELEASE.2024-07-16T23-46-41Z")
)

if ($Mode -eq "LocalCache") {
    $buildImages = @(
        (Get-Setting "LOCAL_BACKEND_PYTHON_IMAGE" "shangji-backend:latest"),
        (Get-Setting "LOCAL_NODE_IMAGE" "node:22-bookworm-slim"),
        (Get-Setting "LOCAL_NGINX_IMAGE" "shangji-frontend:latest")
    )
    if ($IncludeCollector) {
        $buildImages += (Get-Setting "LOCAL_COLLECTOR_PYTHON_IMAGE" "shangji-collector:latest")
    }
    foreach ($image in ($runtimeImages + $buildImages | Select-Object -Unique)) {
        Assert-LocalImage $image
    }
} else {
    $buildImages = @(
        (Get-Setting "PYTHON_IMAGE" "python:3.11-slim"),
        (Get-Setting "NODE_IMAGE" "node:22-alpine"),
        (Get-Setting "NGINX_IMAGE" "nginx:1.27-alpine")
    )
    foreach ($image in ($runtimeImages + $buildImages | Select-Object -Unique)) {
        if (Test-LocalImage $image) {
            Write-Host "ok - local image $image"
        } else {
            Write-Host "warn - local image not found: $image"
        }
    }
}

if ($CheckRegistry) {
    foreach ($image in ($runtimeImages + $buildImages | Select-Object -Unique)) {
        if (Test-RegistryImage $image) {
            Write-Host "ok - registry reachable for $image"
        } elseif ($StrictRegistry) {
            throw "Registry check failed for image: $image"
        } else {
            Write-Host "warn - registry check failed for $image"
        }
    }
}

Write-Host "ok - docker preflight complete ($Mode)"
$global:LASTEXITCODE = 0
