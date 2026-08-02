# Maxi prototype catalogue (PT2)

PT2 reuses the committed P0.17 Maxi 20-product, 20-price point-in-time pilot and P0.19/P0.20 matching and costing evidence. It does not perform live HTTP, fixture refresh, scraping, authentication, or cart operations.

- Catalogue rows: 20
- Prototype subset recipe: RICARDO_0009
- Maxi alone credible for PT3 skip: false
- Decision: Maxi alone is not credible enough to skip PT3; keep the Super C comparison decision eligible.

All product prices are projected as integer cents while preserving package quantity, normalized package context, observed timestamp, source URL, and manual public-web provenance. Variable-weight zucchini remains matched but not costing-ready because no fixed package total was inferred.

The deterministic recipe subset is selected by highest count of required costed lines, then fewest normal-purchase blockers, then recipe ID. Current evidence selects `RICARDO_0009`, which has a partial egg cost and explicit blockers; the full Maxi recipe assessment has no complete recipe costs. Therefore PT2 does not justify skipping PT3.
