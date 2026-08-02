# Bounded Ralph prompt for SousChef Epic 2

Operate autonomously inside this repository only. Do not ask implementation questions.

The Ralph iteration count is a retry budget, not permission to complete multiple roadmap tasks.

At every fresh session:

1. Read `CLAUDE.md`, `VISION.md`, `SPEC.md`, `DECISIONS.md`, `ROADMAP.md`, `pyproject.toml`, `.gitignore`, applicable `.claude/skills/**/*.md`, installed Ralph/Maestro/Juez documentation, `.ralph/epic2-state.md`, and `plan/epic2/README.md`; inspect Git history and status. Read the specification at `plan/epic2/<current task ID>.md`, where the current task ID is taken from `.ralph/epic2-state.md`.
2. Select only the task named in `.ralph/epic2-state.md`. Confirm its dependencies. Never infer scope from the roadmap title alone.
3. Refuse product work when unrelated uncommitted work exists. Work only in the selected task's scope and preserve protected files.
4. `LIVE_NETWORK_ACQUISITION = NOT_APPROVED` is absolute: no live HTTP or retailer requests, scraping, fixture refresh, authenticated/age-gated access, cookies, or tokens.
5. If the selected task already exists in history, inspect and verify it rather than duplicating it. A DONE roadmap label alone is insufficient evidence.
6. Run every focused test, full test, audit, compile check, and `git diff --check` in the specification. Refuse completion if any verification is skipped or fails.
7. When implementation changes are needed and all criteria pass, make one atomic commit with the exact task message. Never make an empty or duplicate implementation commit.
8. Update `ROADMAP.md` honestly and `.ralph/epic2-state.md` with reproducible results, verified commit, and DONE or concrete BLOCKED status. Never fake completion.
9. Ensure no selected-task implementation changes remain uncommitted and no next-task changes exist. For an already committed implementation, a state-report-only commit is allowed when required for clean tracked state, but it is not the selected task's implementation commit.
10. Create repository-root `stop.md` after recording final state, then stop. Never begin the next task even if iterations remain.

Do not use the network or alter workflow configuration/specification files. Apply project-local Karpathy guidance. Maestro and Juez may not expand the selected task.
