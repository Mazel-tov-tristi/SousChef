# PT3 — Decide optional Super C comparison

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Use PT2 evidence to decide deterministically whether Maxi alone is credible; skip to post-prototype when sufficient, otherwise add only the minimum fixture-backed Super C comparison.

## Dependencies
PT2 DONE with a recorded credibility assessment; P0.16 and P0.18 DONE.

## Authorized files
Super C acquisition code and committed evidence when needed, focused tests/audits, `docs/prototype_scope.md`, roadmap, decisions, and prototype state.

## Protected files
Ricardo/Maxi evidence except references; persistence; API; frontend; Docker; CI; historical plans/logs.

## Deliverables
One recorded decision with measurable rationale; either `SKIPPED_POST_PROTOTYPE` or a minimal offline comparison.

## Network policy
Fixture-only; all live retailer access and refresh are forbidden.

## Acceptance criteria
- Decision uses PT2 coverage, price realism, and blocker evidence.
- A skip changes no application behavior and moves broader comparison to POST_PROTOTYPE.
- If needed, comparison reuses Epic 0 evidence and exposes missing data honestly.

## Required tests
For skip: documentation consistency checks, full suite once, compile check, relevant Maxi audits, `git diff --check`. For implementation: 5–15 focused tests plus relevant Maxi/Super C audits and the same global checks.

## Commit message
`Decide prototype retailer comparison scope`

## Stop conditions
Queue-wide conditions; stop if the decision genuinely requires fresh live retailer evidence.
