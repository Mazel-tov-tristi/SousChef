# Ricardo Fixture Corpus

P2.4 defines the reviewed Ricardo acquisition fixture corpus used by the
generic Recipe extractor and the Ricardo recipe adapter. The corpus lives in
`scripts/tests/fixtures/acquisition/recipes/ricardo/` and is intentionally
small, deterministic, and offline.

## Fixture Scope

Fixtures cover parser and adapter behavior only. They do not contain full
recipe instructions, images, reviews, large navigation, tracking markup,
credentials, private metadata, timestamps, or complete copied pages. The
adapter must never fetch or refresh these files from Ricardo during tests or
audits.

Fixture names use `ricardo_<scenario>.html` or `ricardo_<scenario>.json`.
Each file has one primary scenario and appears exactly once in
`manifest.json`.

## Manifest Schema

`manifest.json` stores deterministic expectations for each fixture:

- `fixture_id`
- `relative_path`
- `scenario`
- `source_name`
- `source_type`
- `source_url`
- `capture_mode`
- `provenance_kind`
- `expected_status`
- `expected_title`
- `expected_ingredient_count`
- `expected_canonical_url`
- `expected_source_recipe_id`
- `expected_warning_codes`
- `expected_error_codes`
- `content_sha256`
- `notes`

Entries are sorted by `fixture_id`. Paths are repository-relative file names
under the corpus directory. Hashes are SHA-256 digests of exact fixture bytes.
Optional expectations use `null`; they are not represented as empty strings or
invented values.

## Provenance Categories

`FICTIONAL_SCHEMA_FIXTURE` means the fixture is synthetic evidence created for
parser behavior. It may use approved Ricardo URL shapes so source-boundary code
can be exercised, but it makes no claim that the URL exists publicly.

`NEGATIVE_VALIDATION_FIXTURE` means the fixture intentionally exercises a
controlled failure, warning, invalid canonical, malformed input, missing field,
or unrelated host.

`REDUCED_REVIEWED_SOURCE_EVIDENCE` is reserved for future reduced evidence
derived from already committed, internally reviewed source material. Such a
fixture must name the internal reference in concise notes, require no new
fetch, include only the minimal fields needed for the scenario, and avoid
instructions or unrelated page content.

## Expected Outcomes

The manifest records stable adapter outcomes rather than full serialized
`AcquisitionResult` snapshots. Tests and audits compare status, title,
ingredient count, canonical URL, source recipe ID, warning codes, error codes,
fixture reference, and content hash.

Canonical URL expectations follow the project precedence decision:

1. Explicit structured Recipe URL on an approved Ricardo recipe host.
2. Reviewed source-specific canonical metadata on an approved Ricardo recipe
   host.
3. Request URL fallback.

Canonical candidates outside approved Ricardo hosts are ignored with a
deterministic warning. Evidence-bearing missing-title and missing-ingredients
cases preserve `EXTRACTION_FAILED`; no-evidence fixtures return `UNSUPPORTED`.

## Running Checks

Run the focused corpus tests:

```powershell
$python = "$env:LocalAppData\Programs\Python\Python312\python.exe"
& $python -m pytest scripts/tests/test_ricardo_fixture_corpus.py
```

Run the standalone audit:

```powershell
& $python scripts/audit_ricardo_acquisition_fixtures.py
```

The audit prints one row per fixture and ordered summaries for fixture count,
pass/fail count, expected statuses, provenance categories, warning/error codes,
and manifest hash. Output is deterministic and the command writes no project
files.

## Offline Guarantee

All corpus checks run in fixture mode. They patch the obvious Python network
entry points used elsewhere in the project and fail if those paths are called.
This is a guardrail, not permission to add HTTP clients. Live Ricardo
acquisition, robots handling, retries, rate limiting, caching, snapshots,
database writes, APIs, Maxi, Super C, and P2.5 audit orchestration remain
deferred.

## Adding Or Modifying Fixtures

Change fixtures only from local reviewed evidence. Do not download, refresh, or
scrape public pages for this corpus without explicit approval. Keep each file
below the conservative size limit enforced by tests, update the manifest
expectations and byte hash, and rerun the focused tests plus the audit.

Automated minimization checks catch obvious unsafe content, but they do not
replace manual review. Review fixture diffs for copyright-conscious reduction,
honest provenance, and absence of unnecessary source material before committing.

## Relationship To P2.3 And P2.5

P2.3 introduced the fixture-only Ricardo adapter and starter fixtures. P2.4
reviews and formalizes that fixture corpus with a manifest, tests, audit, and
documentation. P2.5 remains TODO and is limited to later recipe acquisition
audit work; this corpus does not implement that orchestration.
