param(
    [int]$Limit = 20,
    [string]$ApiBaseUrl = $(if ($env:API_BASE_URL) { $env:API_BASE_URL } else { "http://127.0.0.1:8020/api/v1" }),
    [string]$ApiToken = $(if ($env:INTERNAL_API_TOKEN) { $env:INTERNAL_API_TOKEN } elseif ($env:API_TOKEN) { $env:API_TOKEN } elseif ($env:SECURITY_OPERATOR_API_KEY) { $env:SECURITY_OPERATOR_API_KEY } else { "" })
)

$ErrorActionPreference = "Stop"
$headers = @{}
if ($ApiToken) {
    $headers["Authorization"] = "Bearer $ApiToken"
}

Invoke-RestMethod `
    -Uri "$ApiBaseUrl/attachments/archive?limit=$Limit" `
    -Method Post `
    -Headers $headers |
    ConvertTo-Json -Depth 6
