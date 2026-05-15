# GitHub Nightly Push

This project can be backed up to GitHub with a local Git remote plus a Codex nightly automation.

## One-time Setup

1. Create or choose an empty GitHub repository.
2. Bind this workspace:

```powershell
.\scripts\setup-github-remote.ps1 -RemoteUrl https://github.com/<owner>/<repo>.git
```

3. Make the first upload:

```powershell
.\scripts\git-daily-push.ps1
```

If the repository is private, Git for Windows will prompt for GitHub authentication through Git Credential Manager.

## Nightly Upload

The nightly upload script runs the project validation entrypoint first:

```powershell
.\scripts\test-all.ps1
```

Only when tests pass does it commit and push changed files to `origin/main`.

Use this for a manual run:

```powershell
.\scripts\git-daily-push.ps1
```

Use this only when you intentionally want to push without tests:

```powershell
.\scripts\git-daily-push.ps1 -SkipTests
```

## Files Excluded From Git

The repository intentionally excludes local secrets and runtime artifacts, including `.env`, real WeChat config, local databases, logs, output screenshots, build output, caches, and dependencies.
