# PT5 — Build offline end-to-end acquisition command

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Compose proven recipe and retailer paths into one deterministic offline command that emits validated acquisition records for persistence.

## Dependencies
PT1, PT2, PT3, and PT4 DONE or PT3 skipped.

## Authorized files
Acquisition command/modules, scripts, focused tests, docs, roadmap, and prototype state.

## Protected files
Fixture bytes unless a proven defect; persistence schema; API/frontend; Docker; CI; historical plans/logs.

## Deliverables
Offline command, deterministic summary/output contract, blocker reporting, and failure-safe exit behavior.

## Network policy
Offline fixtures only; command must reject unapproved live mode.

## Acceptance criteria
- One invocation processes selected Ricardo and retailer fixtures end to end.
- Repeated runs yield equivalent normalized output and do not mutate source evidence.
- Unsupported/unmatched records remain explicit; no values are fabricated.
- Output is consumable by PT6 without coupling request handlers to acquisition.

## Required tests
5–15 focused command tests; acquisition audits; full suite once; compile check; `git diff --check`.

## Commit message
`Build offline acquisition pipeline command`

## Stop conditions
Queue-wide conditions; stop if implementation would require fixture refresh or public HTTP.
