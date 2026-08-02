---
name: acquisition-canonical-precedence
description: Resolve canonical URLs and deterministic source IDs when a source adapter layers metadata over generic recipe extraction.
metadata:
  tipo: decision
---

# Canonical precedence for source adapters

Treat an explicit canonical URL found in structured recipe data differently from `request.source_url` when the generic extractor used the request URL only as a fallback.

For a source-specific adapter, select the canonical URL in this order:

1. An explicit, stable canonical URL from supported structured recipe evidence.
2. Source-specific canonical metadata backed by reviewed fixture evidence.
3. `request.source_url` as the final fallback.

Validate every candidate against the adapter's approved hosts before accepting it; canonical evidence must never escape the source boundary. After selection, use the final canonical URL for a deterministic URL-derived source recipe ID unless an explicit stable structured `@id` or source-specific identifier wins by precedence.
