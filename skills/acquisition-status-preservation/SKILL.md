---
name: acquisition-status-preservation
description: Preserve evidence-bearing acquisition failures when source adapters apply fallback logic.
metadata:
  tipo: decision
---

# Preserve acquisition status evidence

A source adapter must preserve the generic extractor's `EXTRACTION_FAILED` result when recipe evidence exists but required fields are missing. Return `UNSUPPORTED` only when no supported recipe evidence exists.

Fallback logic may enrich or recover a result when fixture-backed evidence permits it, but it must not silently downgrade controlled extractor errors or erase their evidence. This decision is grounded in `.ralph/logs/iteration-000001-20260802-003738.log` lines 7781-7792 and 9090-9091.
