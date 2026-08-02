# PT9 — Expose minimal prototype API

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Expose only the four routes needed by the prototype workflow.

## Dependencies
PT8 DONE; P1.1 DONE.

## Authorized files
FastAPI routes/schemas/dependencies, focused API tests, docs, roadmap, and prototype state.

## Protected files
Authentication/authorization; acquisition-job/product/price/pantry endpoints; frontend; Docker; CI; unrelated schema; historical plans/logs.

## Deliverables
`GET /api/v1/recipes`, `GET /api/v1/stores`, `POST /api/v1/plans`, and `GET /api/v1/plans/{id}` with OpenAPI-visible typed contracts.

## Network policy
No public network. Test clients are local/in-process.

## Acceptance criteria
- Only planned routes are added and existing health routes remain stable.
- POST returns the service result; stateless retrieval is acceptable when deterministically supported.
- Validation and blockers use stable machine-readable errors/fields.
- Totals, retailer split, shopping list, and pantry effects are represented.

## Required tests
5–15 focused API tests; full suite once; compile check; relevant service audits; `git diff --check`.

## Commit message
`Expose minimal prototype planning API`

## Stop conditions
Queue-wide conditions.
