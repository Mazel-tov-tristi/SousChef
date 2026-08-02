# SousChef Roadmap — Prototype First

This is the single active roadmap. Statuses are `TODO`, `IN_PROGRESS`, `DONE`, or `BLOCKED`. Every unfinished item carries exactly one priority label.

## PROTOTYPE

Goal: demonstrate `select recipes → obtain ingredient requirements → match ingredients to retailer products → calculate realistic prices → apply pantry rules → generate a meal plan and shopping list → display the result in a minimal interface`.

Critical path: **minimum acquisition → minimal persistence → matching and pricing → meal-plan service → minimal API → minimal frontend → end-to-end validation**. Docker is not on this path. Structured logging gates repeated or production-like live acquisition, not fixture-only work.

- PT1 Complete Ricardo acquisition proof — DONE
  - Reuses DONE P2.1–P2.4: contracts, generic extractor, Ricardo adapter, and reviewed offline fixture corpus. PT1 completed the remaining offline orchestration proof without duplicating that work; live freshness evidence remains deferred because `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`.
- PT2 Build minimum viable Maxi catalogue and prices — DONE
  - Reuses DONE Epic 0 Maxi configuration, 20-price pilot, matching, costing, and shopping-list evidence. PT2 projects the existing Maxi pilot into an offline prototype catalogue with integer-cent prices, package/provenance context, explicit recipe blockers, and a deterministic credibility audit. Maxi alone is not credible enough to skip PT3 because there are no complete Maxi recipe costs.
- PT3 Decide whether optional Super C comparison is needed — DONE
  - PT2 did not meet the deterministic Maxi-alone credibility test, so PT3 keeps a minimum fixture-backed Super C comparison. It reuses DONE P0.16/P0.18 evidence, declares no cheaper retailer because both retailers still have zero complete recipe costs, and defers broader retailer comparison to POST_PROTOTYPE.
- PT4 Add shared bounded HTTP policy and structured logging — DONE
  - Absorbs P1.5 and the bounded subset of P2.12. Added deterministic policy contracts for live approval, timeout, retry, rate, and cache behavior; unapproved live acquisition is denied before adapter execution. Added structured JSON logging helpers with recursive redaction and acquisition/app context builders.
- PT5 Build offline end-to-end acquisition command — DONE
  - Composes reviewed Ricardo recipe fixtures with committed Maxi and Super C retailer/store/product/price fixtures into deterministic offline acquisition records for PT6. Live mode is denied under `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`; unsupported and uncostable records remain explicit blockers.
- PT6 Persist the minimum domain model — TODO — PROTOTYPE_REQUIRED
  - Only `Recipe`, `RecipeIngredient`, `CanonicalIngredient`, `Retailer`, `Store`, `Product`, `IngredientProductMatch`, and `PriceObservation`.
- PT7 Build ingredient-product matching and pricing pipeline — TODO — PROTOTYPE_REQUIRED
- PT8 Build meal-plan and shopping-list service — TODO — PROTOTYPE_REQUIRED
- PT9 Expose minimal prototype API — TODO — PROTOTYPE_REQUIRED
  - Only `GET /api/v1/recipes`, `GET /api/v1/stores`, `POST /api/v1/plans`, and `GET /api/v1/plans/{id}`; a stateless plan response is acceptable.
- PT10 Build minimal prototype frontend — TODO — PROTOTYPE_REQUIRED
  - One workflow: show/select recipes, mark pantry items, generate a plan, and show total, retailer split, shopping list, and blockers.
- PT11 Validate the end-to-end prototype — TODO — PROTOTYPE_REQUIRED

Preserved foundation work:

- P1.1 FastAPI — DONE
- P1.2 PostgreSQL — DONE
- P1.3 Alembic — DONE
- P1.4 Minimal Docker environment — BLOCKED — PROTOTYPE_REQUIRED
  - Compose exists, but real lifecycle verification remains blocked because Docker is unavailable. It does not block a local prototype.
- P1.5 Structured logging — DONE (delivered by PT4)

## POST_PROTOTYPE

- Complete retailer catalogues; optional Super C expansion; additional retailers — TODO — POST_PROTOTYPE
- Authentication, user accounts, onboarding, preferences, and personalization — TODO — POST_PROTOTYPE
- Nutrition optimization, Bayesian ranking, multiple ranked alternatives, and advanced substitutions — TODO — POST_PROTOTYPE
- Complete persistence for pantry, plans, guest events, nutrition targets, and history — TODO — POST_PROTOTYPE
- Recipe scaling, classification, cuisine tags, and extended validation — TODO — POST_PROTOTYPE
- Promotions, price confidence, variable-weight refinements, and price analytics dashboard — TODO — POST_PROTOTYPE
- Extended pantry, product, price, shopping-list, optimizer, and acquisition-job APIs — TODO — POST_PROTOTYPE
- Full design system, constraint editor, comparison, explanation, history, and dashboard UI — TODO — POST_PROTOTYPE
- Advanced source-change detection and richer source snapshots — TODO — POST_PROTOTYPE
- Notifications and beta feedback workflows — TODO — POST_PROTOTYPE

## PRODUCTION

- Scheduled acquisition and production acquisition operations — TODO — PRODUCTION_ONLY
- Expanded CI, monitoring, alerts, security review, backups, recovery, and deployment configuration — TODO — PRODUCTION_ONLY
- High availability and large-scale performance tuning — TODO — PRODUCTION_ONLY
- Cart export and delivery integrations — TODO — PRODUCTION_ONLY
- Carbon scoring — TODO — PRODUCTION_ONLY
- Production documentation and release candidate — TODO — PRODUCTION_ONLY

## Historical task archive and mapping

No historical task or verified commit is erased. This archive maps the former roadmap to the active prototype roadmap or deferred scope.

### Completed historical tasks

- P0.1–P0.23 — DONE. Repository/bootstrap, pilot recipe and retailer data, normalization, matching, costing, merged shopping list, OR-Tools prototype, and manual validation remain preserved. P0.20/P0.21 retain the pantry-policy revision; the Epic 0 review remains `CONDITIONAL_GO` because costs are partial.
- P1.1–P1.3 — DONE. FastAPI, verified PostgreSQL, and Alembic foundation remain preserved.
- P2.1–P2.4 — DONE. Acquisition architecture, generic structured-data extraction, Ricardo adapter, and reviewed Ricardo fixture corpus remain preserved. P2.4 is exactly the result recorded by its Ralph history.
- P2.5 → PT1; P2.6–P2.8 → PT2; P2.9–P2.11 → PT3; P2.12 → PT4; P2.14 → PT5.
- P3.3–P3.8 and the minimum portion of P3.13–P3.14 → PT6.
- P5.1 and P5.5–P5.7 → PT7. P6.1–P6.4 and P6.6 → PT8.
- P8.1, P8.2, P8.6, P8.7, and the minimum integration slice of P8.8 → PT9.
- P9.1–P9.3, P9.7, P9.8, P9.11, P9.12, and P9.15 → PT10/PT11.

### Deferred historical tasks

- P2.13 and the advanced/live portions of P2.12/P2.15 — TODO — POST_PROTOTYPE
- P3.1, P3.2, P3.9–P3.12, and non-minimum P3.13/P3.14 — TODO — POST_PROTOTYPE
- P4.1–P4.7 — TODO — POST_PROTOTYPE
- P5.2–P5.4 and non-minimum P5.1/P5.5–P5.7 — TODO — POST_PROTOTYPE
- P6.5, P6.7, and non-minimum P6.1–P6.6 — TODO — POST_PROTOTYPE
- P7.1–P7.6, P7.8, and P7.10 — TODO — POST_PROTOTYPE
- P7.7 — TODO — PRODUCTION_ONLY
- P7.9 — TODO — POST_PROTOTYPE
- P8.3–P8.5, P8.9, P8.10, and non-minimum P8.1/P8.2/P8.6–P8.8 — TODO — POST_PROTOTYPE
- P9.4–P9.6, P9.9, P9.10, P9.13, P9.14, and non-minimum P9.1–P9.3/P9.7/P9.8/P9.11/P9.12/P9.15 — TODO — POST_PROTOTYPE
- P10.1–P10.4 — TODO — POST_PROTOTYPE
- P11.1–P11.3 — TODO — PRODUCTION_ONLY
- P12.1–P12.10 — TODO — PRODUCTION_ONLY

## Prototype operating constraints

- `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`.
- Public HTTP, fixture refresh, scraping, authentication/cookies, and bypass of CAPTCHA, anti-bot controls, or age gates are forbidden until explicit approval exists.
- Never fabricate live evidence. A task that genuinely needs it remains TODO or BLOCKED and stops Ralph.
- Completed work stays DONE; unfinished work is never promoted without its specified evidence.
- Each Ralph iteration completes at most one official PT task and produces one implementation commit on success.
