# Ralph for Epic 2

This is a bounded Codex-only workflow for the single task named in `.ralph/epic2-state.md`. The iteration cap is a retry budget, not permission to advance roadmap tasks.

## Verified tooling

```powershell
pwsh --version
codex --version
Test-Path "$HOME\.local\bin\ralph-loop.ps1"
Get-Command ralph-loop.ps1
Get-Command codex
```

## Launch from the repository root

```powershell
Set-Location "C:\Users\trist\OneDrive\Documents\VibeCoding\souschef"
ralph-loop.ps1 3 prompt-epic2.md
```

When PATH discovery fails:

```powershell
& "$HOME\.local\bin\ralph-loop.ps1" 3 prompt-epic2.md
```

## Inspect logs

```powershell
Get-ChildItem .ralph\logs
```

## Stop manually

```powershell
New-Item stop.md -ItemType File
```

## Resume after review

```powershell
Remove-Item stop.md
ralph-loop.ps1 3 prompt-epic2.md
```

## Inspect final state

```powershell
git status
git log -3 --oneline
Get-Content .ralph\epic2-state.md
Get-Content ROADMAP.md
```
