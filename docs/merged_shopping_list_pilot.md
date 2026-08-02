# Merged shopping-list pilot (P0.21)

Three fixed three-recipe scenarios are aggregated by canonical ingredient, normalized dimension, and retailer before package selection. Pantry checks retain compatible quantities and lineage but create no packages, leftovers, costs, or savings. Optional lines remain separate; normal-purchase blockers stay visible with null costs.

| Scenario | Retailer | Known purchase cost (CAD) | Known savings (CAD) | Purchasable | Blocked |
|---|---|---:|---:|---:|---:|
| SCENARIO_001 | RETAILER_MAXI | n/a | n/a | 0 | 30 |
| SCENARIO_002 | RETAILER_MAXI | n/a | n/a | 0 | 28 |
| SCENARIO_003 | RETAILER_MAXI | 4.17 | 0.00 | 1 | 21 |
| SCENARIO_001 | RETAILER_SUPER_C | 5.99 | 0.00 | 1 | 29 |
| SCENARIO_002 | RETAILER_SUPER_C | 11.98 | 5.99 | 1 | 27 |
| SCENARIO_003 | RETAILER_SUPER_C | 10.16 | 0.00 | 2 | 20 |

All 42 audit invariants pass: **true**. Totals are partial wherever normal-purchase blockers exist and must not be interpreted as complete baskets or retailer comparisons.

## Assumptions

- `normalized_quantity_min` is used without range expansion, density conversion, or inferred quantities.
- Comparisons include only merged normal-purchase groups whose isolated source lines were safely costed.
- Pantry state is unknown; substitutions, cross-retailer splitting, and variable-weight estimation remain out of scope.
- Red wine remains an age-restricted normal purchase and explicit `NO_PRODUCT` blocker because no compliant pilot price exists.

## P0.22 preparation

The future optimizer must exclude pantry checks from package cost and uncertainty penalties while keeping them visible, and must continue treating red wine as a normal-purchase blocker.
