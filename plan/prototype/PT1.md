# PT1 — Complete Ricardo acquisition proof

## Status
TODO — PROTOTYPE_BLOCKER

## Objective
Complete the remaining offline Ricardo acquisition audit proof without duplicating DONE P2.1–P2.4.

## Dependencies
P2.1, P2.2, P2.3, and P2.4 — DONE.

## Authorized files
`scripts/audit_ricardo_acquisition.py`, focused acquisition tests, `docs/`, `ROADMAP.md`, `.ralph/prototype-state.md`, and minimal defects proven in existing Ricardo acquisition code.

## Protected files
Existing fixtures and manifests except a proven defect; `data/`; retailer code; database; Docker; migrations; CI; frontend; historical plans/logs.

## Deliverables
A deterministic orchestration audit over the reviewed corpus, a concise proof report, and explicit separation of offline proof from deferred live freshness evidence.

## Network policy
`LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. No HTTP, fixture refresh, browser, cookies, authentication, or source-control bypass.

## Acceptance criteria
- Audit exercises all reviewed Ricardo scenarios and fails closed on mismatch.
- Existing provenance/status/canonical rules remain intact.
- Output is deterministic, honest about offline evidence, and writes no repository data.
- P2.1–P2.4 remain DONE and unchanged in meaning.

## Required tests
5–15 focused audit/orchestration tests; existing Ricardo focused tests and audit; full suite once; compile check; directly relevant acquisition audits; `git diff --check`.

## Commit message
`Complete offline Ricardo acquisition proof`

## Stop conditions
Stop for queue-wide conditions. If credible completion requires a live Ricardo request, record the exact evidence needed, leave PT1 TODO or BLOCKED, create `stop.md`, and stop.
