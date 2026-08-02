---
name: acquisition-fixture-failure-provenance
description: Preserve deterministic, sanitized fixture provenance on controlled acquisition results after fixture bytes have been safely accepted and read.
metadata:
  tipo: decision
---

# Preserve provenance after fixture observation

Once an explicitly supplied fixture path has been safely resolved, accepted, read, and hashed, every fixture-backed controlled result must retain:

- the deterministic fixture-byte `content_hash`
- the repository-relative `raw_snapshot_reference`
- matching sanitized `Provenance`

This applies to non-success outcomes such as `INVALID_RESPONSE`, `EXTRACTION_FAILED`, and `UNSUPPORTED`, not only successful extraction. Never serialize an absolute path or machine-specific detail.

Failures that occur before fixture acceptance or observation—such as request validation or invalid source identity—must not claim a fixture hash, snapshot reference, or observed-fixture provenance.

Evidence: `.ralph/logs/iteration-000001-20260802-090012.log` lines 14589-14616 show the corpus assertion failure where a decoded fixture error retained its hash but lost its relative snapshot reference; line 15791 records the resulting adapter correction while leaving pre-observation validation failures unchanged.
