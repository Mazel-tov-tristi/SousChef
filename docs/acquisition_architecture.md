# Live data acquisition architecture (P2.1)

## Goals and boundaries

The `app.acquisition` package defines reproducible, typed boundaries for recipe pages and structured data, retailer stores, catalogues, products, prices, and source snapshots. P2.1 contains contracts and deterministic utilities only: it performs no HTTP requests, parses no live page, persists no acquisition record, and registers no Ricardo, Maxi, or Super C adapter.

The package has five concrete responsibilities:

```text
app/acquisition/
  models.py          validated requests, results, evidence, and payloads
  errors.py          controlled error codes, stages, and safe details
  protocols.py       adapter/snapshot protocols and explicit registry
  serialization.py   canonical JSON and SHA-256 helpers
  __init__.py        public contract exports
```

## Request lifecycle and execution modes

Callers construct an `AcquisitionRequest`, explicitly choosing `FIXTURE` or `LIVE`. Fixture requests require a safe repository-relative path. Live requests reject fixture paths. Both retain an HTTP(S) public source URL for attribution, reject URL credentials, and contain no authentication, cookie, or secret fields. When a request ID is omitted, it is a SHA-256 digest of stable request inputs; request time is deliberately excluded.

`FIXTURE` means committed, manually reviewed local evidence. It is the default policy for tests, never refreshes automatically, and never falls back to live access. `LIVE` describes a future bounded public HTTP operation and has no default in the model, so it cannot be selected implicitly. A failed live acquisition returns evidence-backed failure and never invented data.

Adapters return `AcquisitionResult`. Retrieval time describes when SousChef obtained evidence; `PriceObservationPayload.observed_at` separately describes the source price observation. All supplied timestamps must be UTC-aware. Fixture parsing can leave HTTP status null. Raw bodies belong in snapshots and are not automatically embedded in results.

## Controlled vocabulary

Source types are exactly `RECIPE`, `RETAILER_STORE`, `RETAILER_CATALOGUE`, `RETAILER_PRODUCT`, and `RETAILER_PRICE`.

Statuses are `SUCCESS`, `PARTIAL`, `NOT_FOUND`, `UNSUPPORTED`, `EXTRACTION_FAILED`, `NETWORK_ERROR`, `HTTP_ERROR`, `RATE_LIMITED`, `BLOCKED_BY_SOURCE`, `INVALID_SOURCE`, `INVALID_RESPONSE`, `UNCHANGED`, and `CHANGED`.

- `NOT_FOUND`: the requested public resource was not found.
- `UNSUPPORTED`: no adapter supports the source or observed structure.
- `BLOCKED_BY_SOURCE`: access requires authentication, CAPTCHA or anti-bot bypass, age-gate bypass, or another prohibited method.
- `UNCHANGED` and `CHANGED`: future snapshot comparison outcomes, not extraction-success aliases.

A `SUCCESS` result requires a payload, SHA-256 content hash, and provenance. Unknown payload is null. Warnings are deduplicated and sorted. Errors carry a controlled code, stage, safe message, retryability flag, and optional safe details. Stages are request validation, fetch, decode, structured-data discovery, extraction, normalization, and snapshot. Validators reject credential/session keys, stack traces, and absolute filesystem paths.

## Evidence schemas

`Provenance` records source name, HTTP(S) URL, source type, adapter name/version, optional retrieval time, SHA-256 content hash, and a safe fixture or snapshot reference. It makes no ownership, licensing, or permission claim.

`RecipePayload` carries source recipe ID, canonical URL, title, original ingredient strings, source yield/prep/cook/category text, structured-data type, and source language. Fields may be null. It performs no quantity normalization or canonical ingredient matching and has no instructions or downloaded image content.

Retailer intermediate schemas are deliberately source-neutral:

- `StorePayload`: external store ID, retailer/store names, address text, timezone, and canonical URL.
- `ProductPayload`: external product/store IDs, name, brand, package text, canonical URL, optional image URL metadata, and explicit age-restricted/variable-weight flags. Images are not downloaded.
- `PriceObservationPayload`: external product/store IDs, positive `Decimal` amount or null, controlled CAD currency or null, source unit-price and promotion text, UTC observation time, and canonical URL. It makes no inventory claim; a missing price is never represented as zero.

## Interfaces and registry

`AcquisitionAdapter` is a runtime-checkable async protocol exposing source name, adapter version, supported source types, and `acquire(request)`. `RecipeSourceAdapter` and `RetailerSourceAdapter` label the narrower payload families without imposing a base class. `SnapshotStore` defines async byte save/load boundaries but has no implementation in P2.1.

`AdapterRegistry` maps explicit `(source_name, source_type)` pairs to supplied adapters. It performs no module scanning. Unknown pairs return `UNSUPPORTED`; the empty registry contains no implicit source implementation.

## Determinism, fixtures, and snapshots

Future acquisition fixtures belong under:

```text
scripts/tests/fixtures/acquisition/
  recipes/
  maxi/
  super_c/
```

Existing Epic 0 fixtures are not moved. New fixtures must be manually reviewed, minimal, deterministic, free of credentials and personal data, and store source URL/capture metadata separately. Ingredient lists may be retained when permitted and needed for extraction tests; full recipe instructions should not be retained. Tests never perform automatic live refresh.

`SnapshotReference` defines snapshot ID, source identity, source URL/type, content and structure hashes, UTC capture time, and repository-relative path. It does not write a snapshot; storage and change detection belong to P2.13.

Raw content hashing uses exact bytes, or UTF-8 for text, with SHA-256. Canonical payload hashing uses UTF-8 JSON, sorted keys, compact stable separators, deterministic representations for Decimal/enums/timestamps, and rejects absolute `Path` objects. Timestamps affect a hash only when included in the supplied source payload. JSON structure hashing records field paths, list positions, container types, and primitive types while excluding ordinary values. HTML structure hashing is deferred because a universal algorithm would be fragile; a later source-aware snapshot implementation must define it.

## Test and live policy

CI and the complete pytest suite use fixture-mode contracts and make no external requests. Any future live check must be separately invoked, bounded, identifiable, compliant, and must never make a stable test depend on source availability. HTTP transport, user-agent details, and response decoding remain deferred until an approved live acquisition task needs them.

PT4 adds the shared non-transport policy and logging contracts. `BoundedHttpPolicy` caps timeout, retries, backoff, rate, allowed methods, retryable statuses, and cache mode. `AdapterRegistry` denies unapproved live requests before adapter execution. `app.structured_logging` provides canonical JSON event formatting and redacted application/acquisition log contexts. These contracts perform no public HTTP requests and do not refresh fixtures.

Epic 0 importers and retailer evidence remain valid pilot proof and are neither deleted nor rewritten. Their JSON-LD discovery, source-text preservation, Decimal pricing, source URLs, and observation metadata informed these reusable contracts. Later tasks may adapt proven logic behind these interfaces, but `app.acquisition` has no direct coupling to pilot output paths. Generic structured-data extraction is P2.2; Ricardo, Maxi, and Super C adapters follow in their own tasks. Database persistence is deferred to Epic 3.
