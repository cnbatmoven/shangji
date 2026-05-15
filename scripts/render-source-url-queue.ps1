param(
    [string]$ApiBaseUrl = $(if ($env:API_BASE_URL) { $env:API_BASE_URL } else { "http://127.0.0.1:8010/api/v1" }),
    [string]$ApiToken = $(
        if (-not [string]::IsNullOrWhiteSpace($env:INTERNAL_API_TOKEN)) { $env:INTERNAL_API_TOKEN }
        elseif (-not [string]::IsNullOrWhiteSpace($env:API_TOKEN)) { $env:API_TOKEN }
        elseif (-not [string]::IsNullOrWhiteSpace($env:SECURITY_REVIEWER_API_KEY)) { $env:SECURITY_REVIEWER_API_KEY }
        elseif (-not [string]::IsNullOrWhiteSpace($env:SECURITY_OPERATOR_API_KEY)) { $env:SECURITY_OPERATOR_API_KEY }
        elseif (-not [string]::IsNullOrWhiteSpace($env:SECURITY_ADMIN_API_KEY)) { $env:SECURITY_ADMIN_API_KEY }
        else { "" }
    ),
    [int]$Limit = 10,
    [switch]$NoRender
)

$ErrorActionPreference = "Stop"

$api = $ApiBaseUrl.TrimEnd("/")
$headers = @{ "Content-Type" = "application/json" }
if (-not [string]::IsNullOrWhiteSpace($ApiToken)) {
    $headers["Authorization"] = "Bearer $ApiToken"
}

if (-not $NoRender) {
    $rendererHealth = Invoke-RestMethod `
        -Uri "$api/health/renderer" `
        -Method Get `
        -Headers $headers `
        -TimeoutSec 30
    if ($rendererHealth.status -ne "ok") {
        throw "Browser renderer is not ready (status=$($rendererHealth.status), enabled=$($rendererHealth.enabled)). Enable SOURCE_RENDER_BROWSER_ENABLED and verify Playwright/Node in the backend runtime before processing the render queue."
    }
}

$payload = @{
    limit = [Math]::Max(1, [Math]::Min($Limit, 500))
    render_js = -not $NoRender
    status = "needs_render"
    review_status = "pending"
} | ConvertTo-Json -Depth 4

Invoke-RestMethod `
    -Uri "$api/maintenance/source-url-reviews/run" `
    -Method Post `
    -Headers $headers `
    -Body $payload `
    -TimeoutSec 600
