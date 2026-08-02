# Generic recipe structured-data extractor (P2.2)

## Supported formats

The generic extractor accepts supplied local fixture content as `str` or `bytes`.
It supports HTML containing `<script type="application/ld+json">`, raw JSON-LD
objects, raw JSON-LD arrays, and schema.org `@graph` containers.

The extractor does not fetch, render, scrape, or refresh content. It parses only
the bytes or text explicitly passed by the caller, or the content of an
explicitly supplied local fixture path through the file helper.

## JSON-LD Recipe discovery

Recipe candidates are discovered from JSON-LD dictionaries whose `@type` is one
of:

```text
Recipe
https://schema.org/Recipe
http://schema.org/Recipe
```

`@type` arrays are supported when any entry is one of those values. Unrelated
JSON-LD blocks are ignored. Nested dictionaries and arrays are searched in stable
document order, including entries inside `@graph`.

## Multiple candidates

The extractor never merges Recipe objects. When more than one Recipe candidate
is present, it selects exactly one using deterministic scoring:

1. Prefer a candidate whose own URL evidence matches the supplied `source_url`.
2. Otherwise prefer the most complete candidate, based on supported core and
   optional fields.
3. Use earliest document order as the final tie-breaker.

## Required and optional fields

`SUCCESS` requires a nonempty title and at least one valid ingredient string.
Title comes from `name`, with `headline` used only as a conservative fallback.

The extractor maps supported evidence into `RecipePayload` fields:

```text
source_recipe_id
canonical_url
title
recipe_ingredients
yield_text
prep_time_text
cook_time_text
category_text
structured_data_type
source_language
```

Yield, prep time, cook time, category, URL, ID, and language are optional. Missing
optional fields are left null.

## Ingredient preservation

Only `recipeIngredient` is read. Ingredient strings are trimmed at the outer
edges, source order is preserved, punctuation is preserved, duplicate lines are
preserved, and the extractor performs no quantity parsing, unit normalization,
canonical ingredient matching, deduplication, or translation. Non-string or empty
entries are ignored with controlled warnings. If no valid ingredient string
remains, extraction fails.

## Status behavior

The extractor returns P2.1 acquisition statuses:

```text
SUCCESS
PARTIAL
UNSUPPORTED
EXTRACTION_FAILED
INVALID_RESPONSE
```

`PARTIAL` is used when a Recipe payload is usable but some ingredient entries are
invalid. `UNSUPPORTED` means valid input contained no supported Recipe JSON-LD.
`EXTRACTION_FAILED` means Recipe JSON-LD existed but required fields were missing
or unsafe. `INVALID_RESPONSE` means supplied JSON or JSON-LD script content could
not be decoded safely.

Warnings and errors use the P2.1 controlled result model and avoid stack traces,
absolute fixture paths, raw HTML bodies, cookies, tokens, credentials, and other
sensitive content.

## Deterministic IDs

`source_recipe_id` is derived from stable evidence in this order:

1. explicit `@id`
2. canonical URL
3. content-derived SHA-256 identifier

The extractor does not use random UUIDs or timestamps. Result request IDs,
content hashes, structure hashes, warnings, and serialized output are stable for
repeated extraction of the same fixture.

## Fixture policy

Fixtures for this task live under:

```text
scripts/tests/fixtures/acquisition/recipes/
```

They are fictional, minimal, deterministic, and limited to title, ingredient
lines, yield, time, category, URL metadata, language metadata, and small
unrelated page structure. They do not contain full recipe instructions or images.

## No-network guarantee

The extractor imports no HTTP client and makes no network request during import
or execution. Tests patch common network functions to fail if a request is
attempted. Live acquisition remains unapproved for P2.2.

## Explicitly unsupported

P2.2 does not support live fetching, HTTP clients, robots handling, rate
limiting, retries, caching, source-specific selectors, microdata, RDFa, OpenGraph
fallbacks, free-form HTML ingredient scraping, browser rendering, JavaScript
execution, quantity parsing, unit normalization, canonical ingredient matching,
database persistence, or API endpoints.

## Relationship to later work

The P2.3 Ricardo adapter may call this generic extractor before adding
source-specific behavior, but this task does not implement Ricardo logic.
Retailer acquisition remains deferred to later Epic 2 tasks. HTTP acquisition,
snapshots, structural change detection, retries, rate limiting, caching, and
HTML fallback extraction are also deferred to their own roadmap tasks.
