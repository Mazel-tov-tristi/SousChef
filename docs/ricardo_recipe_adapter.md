# Ricardo Recipe Adapter

P2.3 adds a fixture-only Ricardo recipe adapter for the controlled source name
`ricardo`. It supports only `RECIPE` acquisition and accepts public Ricardo
recipe URLs on `ricardocuisine.com` or `www.ricardocuisine.com` with the
conservative recipe paths `/en/recipes/` and `/fr/recettes/`.

The adapter never performs live HTTP, browser automation, image download,
fixture refresh, authentication, cookie use, CAPTCHA handling, age-gate access,
or anti-bot bypass. `LIVE` mode returns `BLOCKED_BY_SOURCE` in P2.3 before any
request can be made. Fixture mode reads only the repository-relative path
explicitly supplied in `AcquisitionRequest.fixture_path`; unsafe, missing, or
absolute paths return controlled results without exposing machine paths.

Extraction always calls the generic P2.2 schema.org Recipe extractor first. A
narrow Ricardo fallback is used only for reviewed local fixture markers and
ordinary metadata: canonical link, language, stable recipe id, title,
ingredient source lines, yield, prep time, cook time, and category. It does not
extract full instructions, descriptions, image bytes, product data, prices,
quantities, normalized units, translations, canonical ingredient matches, API
records, or database rows.

`SUCCESS` requires a valid Ricardo source identity, a nonempty title, and at
least one ingredient line. Missing required fields return `EXTRACTION_FAILED`;
valid fixtures with no supported recipe evidence return `UNSUPPORTED`;
malformed structured data without fallback evidence returns `INVALID_RESPONSE`;
unrelated hosts return `INVALID_SOURCE`. Malformed unrelated JSON-LD blocks may
be ignored when a valid Recipe block remains.

Ingredient text is preserved in source order, including duplicates, punctuation,
and accents, with only outer whitespace trimmed. Yield, prep time, cook time,
category, and language are preserved only when present. Canonical URLs prefer a
valid Recipe JSON-LD URL, then valid canonical-link metadata, then the request
URL. Canonical candidates outside approved Ricardo hosts are ignored with a
deterministic warning.

Source recipe IDs prefer explicit structured-data IDs, then reviewed Ricardo
metadata IDs, then the canonical Ricardo URL, then a deterministic content hash
fallback. Provenance records the controlled source name, source URL, source
type, adapter name and version, SHA-256 content hash, and repository-relative
fixture reference. It serializes no absolute Windows paths, credentials, raw
HTML, stack traces, cookies, or tokens.

Fixtures live under
`scripts/tests/fixtures/acquisition/recipes/ricardo/`. They are reduced,
deterministic, copyright-conscious evidence snippets and are not refreshed
automatically. P2.4 remains responsible for broader recipe extraction fixture
coverage and auditing. Live Ricardo acquisition, HTTP policy, rate limiting,
retries, caching, persistence, snapshots, and API exposure remain deferred.
