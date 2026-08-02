# PT2 — Build minimum viable Maxi catalogue and prices

## Status
TODO — PROTOTYPE_BLOCKER

## Objective
Turn the DONE Epic 0 Maxi pilot into the smallest fixture-backed catalogue and realistic price input sufficient for the prototype.

## Dependencies
PT1 DONE; P0.15, P0.17, P0.19–P0.21 DONE.

## Authorized files
Maxi acquisition modules, existing Maxi fixtures/data where extension is supported by committed evidence, focused tests/audits, docs, roadmap, and prototype state.

## Protected files
Ricardo corpus; Super C scope; database/migrations; Docker; CI; frontend; historical plans/logs.

## Deliverables
Bounded offline Maxi store/catalogue/price path, provenance and realistic money/package fields, coverage/blocker audit, and credibility assessment for PT3.

## Network policy
Fixture-only. No public HTTP, refresh, scraping, authentication/cookies, or bypass behavior.

## Acceptance criteria
- Reuses rather than duplicates the 20-price pilot and matching evidence.
- Catalogue supports a documented prototype recipe subset with explicit unmatched blockers.
- Prices are integer cents with package/quantity context and honest provenance.
- Deterministic audit states whether Maxi alone is credible for the prototype.

## Required tests
5–15 focused tests; Maxi price and matching audits; full suite once; compile check; directly relevant pilot audits; `git diff --check`.

## Commit message
`Build minimum viable Maxi prototype catalogue`

## Stop conditions
Queue-wide conditions; stop before any unapproved live Maxi evidence collection.
