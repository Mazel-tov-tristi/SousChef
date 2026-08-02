# Pilot recipe costing (P0.20)

The pilot calculates proportional consumed cost and isolated whole-package purchase cost separately. It uses exact decimal arithmetic, `ROUND_HALF_UP` monetary rounding, strict mass/volume/count compatibility, and deterministic product ranking. Pantry checks remain visible with null costs outside base totals. Optional ingredients are retained separately. Leftovers are not shared.

## Results

- Retailer-recipe results: 20 (complete 0, partial 7, blocked 13)
- Evaluated ingredient records: 268
- Required costed records: 7
- Automatic pantry checks: 42
- Conditional pantry checks with unknown state: 12
- Optional excluded records: 2
- Variable-weight blockers: 10
- All audit invariants pass: true

Totals are diagnostic partial sums only. No retailer winner is declared because coverage is incomplete and products are not necessarily equivalent.

## Conservative assumptions

The parsed minimum normalized quantity is used. No densities, package totals, quantities, prices, substitutions, or serving counts are inferred. Red wine remains a required normal-purchase, age-restricted ingredient; no compliant pilot price exists, so it remains an explicit `NO_PRODUCT_MATCH` blocker.
