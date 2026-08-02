# Ricardo Offline Acquisition Proof

PT1 completes the remaining Ricardo acquisition proof as a deterministic
offline orchestration audit. It does not change the P2.1-P2.4 result: the
contracts, generic extractor, Ricardo adapter, and reviewed fixture corpus
remain the foundation.

## Scope

The audit command is `scripts/audit_ricardo_acquisition.py`. It loads the
reviewed Ricardo manifest, builds fixture-mode `AcquisitionRequest` objects for
every entry, routes them through `AdapterRegistry[ricardo_recipe]`, and compares
the resulting `AcquisitionResult` values to the manifest. It fails closed on
status, title, ingredient count, canonical URL, source recipe ID, warning code,
error code, content hash, snapshot reference, provenance reference, or live-only
metadata mismatches.

The audit writes no repository data. Its output is deterministic text intended
for CI logs and Ralph evidence.

## Evidence Boundary

`LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. PT1 uses only committed fixtures and
does not fetch, refresh, scrape, authenticate, use cookies, or bypass source
controls. Common Python network entry points are denied during the audit.

Offline proof is therefore limited to orchestration over the reviewed corpus.
Live freshness evidence for Ricardo remains `DEFERRED_NOT_APPROVED` until a
future task has explicit human approval, lawful source controls, and a bounded
HTTP policy.

## Current Audit Summary

- Audit version: `PT1-1.0`
- Manifest SHA-256:
  `1b291190063554483ac8434a89d0b21a9679525b6f64593635135f8509926981`
- Evidence hash:
  `a30f5535dc06b4da640c49bfa89311d0a71223b795935fc4b15baf6520462a2a`
- Fixture count: 12
- Expected passing rows: 12
- Status coverage: `SUCCESS` 7, `EXTRACTION_FAILED` 2, `INVALID_RESPONSE` 1,
  `INVALID_SOURCE` 1, `UNSUPPORTED` 1
- Provenance categories: `FICTIONAL_SCHEMA_FIXTURE` 5,
  `NEGATIVE_VALIDATION_FIXTURE` 7
- Required command:
  `& "$env:LocalAppData\Programs\Python\Python312\python.exe" scripts/audit_ricardo_acquisition.py`

This is deterministic offline evidence only. It is not a claim that the public
Ricardo website is currently fresh, reachable, or unchanged.
