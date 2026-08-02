# Ralph Autonomous Prototype Queue

The active workflow reads `.ralph/prototype-state.md` and executes the queue back-to-back. One fresh Codex iteration may complete at most one official task. Successful tasks advance state and do not create `stop.md`; the next iteration continues automatically. Epic 2 state and logs remain historical evidence.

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
ralph-loop.ps1 15 prompt-prototype-queue.md
```

When PATH discovery fails:

```powershell
& "$HOME\.local\bin\ralph-loop.ps1" 15 prompt-prototype-queue.md
```

## Inspect logs

```powershell
Get-ChildItem .ralph\logs
```

## Stop behavior

Ralph creates `stop.md` only for a real blocker, failed verification, unavailable approval, unsafe ambiguity, or an empty queue. `LIVE_NETWORK_ACQUISITION = NOT_APPROVED` forbids public HTTP and fixture refresh.

## Resume after review

```powershell
Remove-Item stop.md
ralph-loop.ps1 15 prompt-prototype-queue.md
```

## Inspect final state

```powershell
git status
git log -3 --oneline
Get-Content .ralph\prototype-state.md
Get-Content ROADMAP.md
```
