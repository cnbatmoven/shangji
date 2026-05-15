param(
    [int]$Limit = 50,
    [int]$Pages = 1,
    [int]$CcgpPages = 0,
    [string]$ApiBaseUrl = $(if ($env:API_BASE_URL) { $env:API_BASE_URL } else { "http://127.0.0.1:8020/api/v1" }),
    [string]$ApiToken = $(if ($env:INTERNAL_API_TOKEN) { $env:INTERNAL_API_TOKEN } elseif ($env:API_TOKEN) { $env:API_TOKEN } elseif ($env:SECURITY_OPERATOR_API_KEY) { $env:SECURITY_OPERATOR_API_KEY } else { "" })
)

$ErrorActionPreference = "Stop"

if ($CcgpPages -gt 0) {
    $Pages = $CcgpPages
}

$body = @{
    source = "public"
    pages = $Pages
    limit = $Limit
} | ConvertTo-Json
$headers = @{}
if ($ApiToken) {
    $headers["Authorization"] = "Bearer $ApiToken"
}

Invoke-RestMethod `
    -Uri "$ApiBaseUrl/collectors/run" `
    -Method Post `
    -Headers $headers `
    -ContentType "application/json" `
    -Body $body |
    ConvertTo-Json -Depth 8
