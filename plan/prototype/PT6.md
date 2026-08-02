# PT6 — Persist the minimum domain model

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Persist only the eight entities required by the functional prototype.

## Dependencies
PT5 DONE; P1.2 and P1.3 DONE.

## Authorized files
Database models/repositories, Alembic revisions, persistence tests, docs, roadmap, and prototype state.

## Protected files
Acquisition fixtures; Docker; CI; frontend; authentication/users/preferences/pantry tables/plan-history tables; historical plans/logs.

## Deliverables
`Recipe`, `RecipeIngredient`, `CanonicalIngredient`, `Retailer`, `Store`, `Product`, `IngredientProductMatch`, and `PriceObservation` models, migration, and idempotent import boundary.

## Network policy
No public network. Local configured PostgreSQL may be used; unavailable optional infrastructure must be reported honestly.

## Acceptance criteria
- Exactly the minimum domain scope is introduced with explicit keys/constraints.
- Money is cents; quantities and provenance remain explicit.
- Offline acquisition output imports without duplicates and preserves relationships.
- Migration upgrade/downgrade and repository behavior are verified.

## Required tests
5–15 focused model/import tests; migration checks against available local PostgreSQL; full suite once; compile check; directly relevant audits; `git diff --check`.

## Commit message
`Persist minimum prototype domain model`

## Stop conditions
Queue-wide conditions; absence of required verified PostgreSQL is an unmet dependency, not permission to fake migration evidence.
