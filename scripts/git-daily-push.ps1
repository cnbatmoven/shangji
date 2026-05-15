param(
  [string]$Branch = "main",
  [string]$MessagePrefix = "nightly update",
  [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if (-not (Test-Path ".git")) {
  throw "This directory is not a Git repository. Run scripts/setup-github-remote.ps1 first."
}

try {
  $remote = git remote get-url origin 2>$null
} catch {
  $remote = ""
}

if (-not $remote) {
  throw "Git remote 'origin' is not configured. Run scripts/setup-github-remote.ps1 -RemoteUrl <url> first."
}

if (-not $SkipTests) {
  & "$PSScriptRoot\test-all.ps1"
}

git add -A

git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
  Write-Host "No changes to commit."
  exit 0
}

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
git commit -m "$MessagePrefix $timestamp"
git branch -M $Branch
git push origin "HEAD:$Branch"
