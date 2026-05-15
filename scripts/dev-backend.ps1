param(
  [switch]$Install
)

$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\..\backend"
$createdVenv = $false
if (-not (Test-Path ".venv")) {
  python -m venv .venv
  $createdVenv = $true
}
.\.venv\Scripts\Activate.ps1
if ($Install -or $createdVenv) {
  python -m pip install -r requirements.txt
}
python -m alembic upgrade head
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8020
