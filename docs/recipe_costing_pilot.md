# Pilot recipe costing (P0.20)

The pilot calculates proportional consumed cost and isolated whole-package purchase cost separately. It uses exact decimal arithmetic, `ROUND_HALF_UP` monetary rounding, strict mass/volume/count compatibility, and deterministic product ranking. Optional ingredients are retained and costed separately when safe. Leftovers are not shared.

## Results

- Retailer-recipe results: 20 (complete 0, partial 17, blocked 3)
- Evaluated ingredient records: 268
- Required costed records: 27
- Optional excluded records: 2
- Variable-weight blockers: 10
- All audit invariants pass: true

Totals are diagnostic partial sums only. No retailer winner is declared because coverage is incomplete and products are not necessarily equivalent.

## Conservative assumptions

The parsed minimum normalized quantity is used. No densities, package totals, quantities, prices, substitutions, or serving counts are inferred. Only yields matching a positive numeric `serving(s)` form support per-serving costs.
