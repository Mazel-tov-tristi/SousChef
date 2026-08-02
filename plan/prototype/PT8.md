# PT8 — Build meal-plan and shopping-list service

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Generate one coherent plan and retailer-grouped shopping list from selected recipes, pantry state, matches, and prices.

## Dependencies
PT7 DONE; Epic 0 shopping-list and OR-Tools pilots DONE.

## Authorized files
Planning/shopping services, focused tests/audits, docs, roadmap, and prototype state.

## Protected files
API/frontend; schema expansion; acquisition fixtures; Docker; CI; nutrition/carbon/personalization/ranked alternatives; historical plans/logs.

## Deliverables
Typed request/result service, ingredient aggregation, pantry deduction, package calculation, retailer split, total, and blockers.

## Network policy
Fully offline.

## Acceptance criteria
- Selected recipes are planned together, not optimized independently.
- Pantry-check exclusions stay visible with null excluded costs; purchase-required items are costed.
- Totals reconcile with retailer groups and shopping lines.
- One deterministic result is sufficient; infeasibility is explicit.

## Required tests
5–15 focused tests; shopping-list/meal-plan audits; full suite once; compile check; `git diff --check`.

## Commit message
`Build prototype meal plan service`

## Stop conditions
Queue-wide conditions.
