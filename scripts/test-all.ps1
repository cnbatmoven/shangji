param(
    [switch]$IncludeE2E
)

$ErrorActionPreference = "Stop"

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

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Pytest = Join-Path $Backend ".venv\Scripts\pytest.exe"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"

Write-Host "== Backend pytest =="
Push-Location $Backend
try {
    if (Test-Path $Pytest) {
        Invoke-Checked -Name "Backend pytest" -Command { & $Pytest -q }
    } else {
        Invoke-Checked -Name "Backend pytest" -Command { python -m pytest -q }
    }
} finally {
    Pop-Location
}

Write-Host "== Python compile =="
Push-Location $Backend
try {
    if (Test-Path $Python) {
        Invoke-Checked -Name "Python compile" -Command { & $Python -m compileall -q app ..\collector\collector }
        Invoke-Checked -Name "Alembic heads" -Command { & $Python -m alembic heads }
    } else {
        Invoke-Checked -Name "Python compile" -Command { python -m compileall -q app ..\collector\collector }
        Invoke-Checked -Name "Alembic heads" -Command { python -m alembic heads }
    }
} finally {
    Pop-Location
}

Write-Host "== Frontend tests =="
Push-Location $Frontend
try {
    Invoke-Checked -Name "Frontend tests" -Command { npm test }
} finally {
    Pop-Location
}

Write-Host "== Frontend build =="
Push-Location $Frontend
try {
    Invoke-Checked -Name "Frontend build" -Command { npm run build }
} finally {
    Pop-Location
}

if ($IncludeE2E) {
    Write-Host "== Frontend E2E =="
    Push-Location $Frontend
    try {
        Invoke-Checked -Name "Frontend E2E" -Command { npm run test:e2e }
    } finally {
        Pop-Location
    }
}
