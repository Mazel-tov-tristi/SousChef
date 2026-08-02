---
name: windows-git
description: Use for every Git operation in this Windows/PowerShell repository.
metadata:
  tipo: pitfall
---

Bare `git` is not on `PATH`; its observable symptom is a `CommandNotFoundException` stating that `git` is not recognized. From the first repository check onward, invoke `C:\Program Files\Git\cmd\git.exe` explicitly, preferably through a task-local variable:

```powershell
$git = 'C:\Program Files\Git\cmd\git.exe'
& $git status --short
```

Both `.ralph/logs/iteration-000001-20260802-000840.log` and `.ralph/logs/iteration-000001-20260802-001847.log` record repeated bare-`git` failures followed by success with this explicit path.
