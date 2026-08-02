# PT7 — Build matching and pricing pipeline

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Produce explainable ingredient-product matches and realistic package-aware prices from persisted prototype data.

## Dependencies
PT6 DONE; Epic 0 matching and costing pilots DONE.

## Authorized files
Matching/pricing services, repositories, focused tests/audits, docs, roadmap, and prototype state.

## Protected files
Acquisition evidence; schema beyond PT6 entities; API/frontend; Docker; CI; advanced substitutions/analytics; historical plans/logs.

## Deliverables
Deterministic candidate matching, selected-match provenance/confidence, package/quantity costing, retailer totals, and blockers.

## Network policy
Fully offline.

## Acceptance criteria
- Reuses proven canonical and pilot logic where valid.
- Never silently substitutes; unmatched/ambiguous/regulated cases are blockers.
- Money uses integer cents and purchasing quantities are explainable.
- Same inputs produce the same matches and totals.

## Required tests
5–15 focused tests; matching and costing audits; full suite once; compile check; `git diff --check`.

## Commit message
`Build prototype matching and pricing pipeline`

## Stop conditions
Queue-wide conditions; insufficient fixture coverage remains an explicit blocker rather than fabricated catalogue data.
