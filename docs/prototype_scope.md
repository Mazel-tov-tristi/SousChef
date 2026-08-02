# SousChef Functional Prototype Scope

## User flow

The single prototype workflow shows recipes, lets a user select recipes and mark pantry items, generates a plan, then displays realistic total price, retailer split, shopping list, and explicit blockers.

## Included features

- Offline, reproducible recipe and minimum retailer acquisition from reviewed fixtures.
- The minimum eight-entity persistence model documented in `ROADMAP.md`.
- Explainable ingredient-to-product matching, package pricing in cents, and pantry rules.
- One meal-plan and shopping-list service.
- Four versioned API routes and one minimal frontend workflow.
- Deterministic end-to-end demo and validation.

## Excluded features

Authentication, accounts, personalization, nutrition optimization, carbon scoring, Bayesian ranking, ranked alternatives, advanced substitutions, complete retailer catalogues, scheduled acquisition, advanced change detection, analytics dashboards, notifications, cart export, delivery, high availability, and large-scale tuning are post-prototype or production work.

## Critical path

`minimum acquisition → minimal persistence → matching and pricing → meal-plan service → minimal API → minimal frontend → end-to-end validation`

Docker cannot block the local prototype. Structured logging is required before repeated or production-like live acquisition, but fixture-only work may proceed without it.

## Offline demo scenario

Using committed Ricardo, Maxi, and Super C evidence, the demo loads a bounded recipe set and retailer catalogue, selects recipes, applies explicit pantry availability, matches purchasable ingredients to products, computes package-aware prices, generates one plan and retailer-grouped shopping list, and renders totals and unresolved blockers. It performs no network requests and never represents fixture data as fresh live data.

## Completion definition

PT1–PT11 are verified; the workflow runs from a clean checkout with documented local prerequisites; focused tests, relevant audits, full suite, compile check, and end-to-end scenario pass; prices and pantry exclusions are honest; blockers remain visible; and no excluded feature is required.

## Known limitations

The prototype uses a deliberately small catalogue and reviewed offline evidence, may return a stateless plan, does not promise current checkout totals, and does not perform purchasing. P1.4 remains BLOCKED until Docker lifecycle checks can run.

## Ralph autonomous queue

Ralph reads the durable current task, performs one official task per fresh iteration, verifies it, makes one implementation commit, advances state, and lets the next iteration continue. Successful work does not generate a stop marker. Retry budget does not authorize multiple tasks in one iteration.

## Network approval gate

`LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. Ralph may run fixture-only work but may not make public HTTP requests, refresh fixtures, scrape sources, use authentication/cookies, or bypass controls. A genuine need for live evidence is recorded exactly; the task remains TODO or BLOCKED, `stop.md` is created, and the queue stops.

## PT3 retailer comparison decision

PT3 keeps Super C in the minimum offline comparison because PT2 did not prove Maxi alone credible. Maxi has 1 recipe with any costed normal-purchase line and 98 normal-purchase blockers; Super C has 6 recipes with costed lines and 93 normal-purchase blockers. Both retailers still have zero complete recipe costs, so PT3 declares no cheaper retailer and makes no application behavior change. Broader retailer comparison remains POST_PROTOTYPE.
