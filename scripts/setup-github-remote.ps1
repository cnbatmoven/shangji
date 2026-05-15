param(
  [Parameter(Mandatory = $true)]
  [string]$RemoteUrl,

  [string]$Branch = "main",
  [switch]$Push
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not (Test-Path ".git")) {
  git init -b $Branch
}

$existingRemote = git remote get-url origin 2>$null
if ($LASTEXITCODE -eq 0 -and $existingRemote) {
  git remote set-url origin $RemoteUrl
} else {
  git remote add origin $RemoteUrl
}

if (-not (git config user.name)) {
  git config user.name "cnbatmoven"
}

if (-not (git config user.email)) {
  git config user.email "251182366+cnbatmoven@users.noreply.github.com"
}

Write-Host "origin -> $(git remote get-url origin)"

if ($Push) {
  git branch -M $Branch
  git push -u origin $Branch
}
