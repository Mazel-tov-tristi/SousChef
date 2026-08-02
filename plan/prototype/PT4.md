# PT4 — Add bounded HTTP policy and structured logging

## Status
TODO — PROTOTYPE_REQUIRED

## Objective
Complete P1.5 and the shared bounded policy needed before any future repeated or production-like live acquisition while preserving offline behavior.

## Dependencies
PT3 resolved or skipped; P1.1 and P2.1 DONE.

## Authorized files
Shared logging/configuration/acquisition policy modules, focused tests, docs, roadmap, and prototype state.

## Protected files
Fixtures/data; source-specific scraping behavior; database/migrations; Docker; CI; API/frontend features; historical plans/logs.

## Deliverables
Structured application/acquisition logs; redaction; bounded timeout/rate/retry/cache policy contracts; offline denial retained.

## Network policy
No live requests. Policy is tested with local fakes/transports only.

## Acceptance criteria
- Machine-readable logs include stable event/context fields and omit secrets/cookies/body payloads.
- Shared policy bounds timeouts, retries, request rate, and cache behavior deterministically.
- Live mode remains denied without explicit approval; fixture tests make no network calls.
- P1.5 becomes DONE only after verification; P1.4 remains BLOCKED.

## Required tests
5–15 focused logging/policy tests; full suite once; compile check; directly relevant audits; `git diff --check`.

## Commit message
`Add bounded acquisition policy and structured logging`

## Stop conditions
Queue-wide conditions; no live policy probe is authorized.
