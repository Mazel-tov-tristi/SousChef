# SousChef Decision Log

Placeholder for architectural and product decisions. The decision log will be established in roadmap task P0.6.

## Pantry purchasing policy

SousChef classifies ingredients as automatic pantry checks, conditional pantry checks, or normal purchases.

Pantry-check items remain visible but are excluded from the default purchase total while pantry state is unknown. Excluded costs are null, never zero.

Red wine remains a normal costed recipe ingredient and is marked age restricted. Purchasing actions for regulated products require future lawful account and retailer controls.

## Acquisition-first roadmap priority

Live acquisition validation is prioritized before the complete domain model and user-facing application because source reliability is the primary unresolved product risk.

## Explicit acquisition adapters and evidence boundaries

SousChef uses explicit source adapters behind typed acquisition contracts.
Generic structured-data extraction is attempted before source-specific recipe
logic when appropriate.

Fixture-based deterministic tests are the default. Live acquisition is bounded,
explicit, and separated from CI-stable tests. Adapters return controlled failure
statuses rather than inventing data or bypassing source controls.

## Prototype-first delivery and autonomous queue

The active roadmap is organized around one functional offline prototype rather than completion of every production epic. Its critical path is minimum acquisition, minimal persistence, matching/pricing, meal-plan service, minimal API, minimal frontend, and end-to-end validation. Docker remains useful but cannot gate the local prototype.

Ralph selects only `.ralph/prototype-state.md`'s current task. Each fresh iteration may complete at most one official PT task and normally creates one implementation commit containing code, verification record, roadmap status, and queue advancement. Ordinary success does not create `stop.md`, allowing the launcher to continue back-to-back.

Live network acquisition remains a human approval boundary: `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. Fixture-only execution is permitted; a genuine live requirement stops the queue without fabricated evidence.
