# Merged shopping-list pilot (P0.21)

Three fixed three-recipe scenarios are aggregated by canonical ingredient, normalized dimension, and retailer before package selection. Exact decimal and fraction arithmetic is used. Optional lines are preserved separately; incompatible, unknown, missing-quantity, and variable-weight requirements stay visible with null costs.

| Scenario | Retailer | Known purchase cost (CAD) | Known savings (CAD) | Purchasable | Blocked |
|---|---|---:|---:|---:|---:|
| SCENARIO_001 | RETAILER_MAXI | 10.68 | 17.98 | 2 | 34 |
| SCENARIO_002 | RETAILER_MAXI | 19.28 | 10.29 | 3 | 31 |
| SCENARIO_003 | RETAILER_MAXI | 13.16 | 0.00 | 2 | 24 |
| SCENARIO_001 | RETAILER_SUPER_C | 22.47 | 28.98 | 3 | 33 |
| SCENARIO_002 | RETAILER_SUPER_C | 37.21 | 16.73 | 4 | 30 |
| SCENARIO_003 | RETAILER_SUPER_C | 24.65 | 0.00 | 3 | 23 |

All 30 audit invariants pass: **true**. Totals are partial wherever blockers exist and must not be interpreted as complete baskets or retailer comparisons.

## Assumptions

- `normalized_quantity_min` is used without range expansion, density conversion, or inferred quantities.
- Comparisons include only merged groups for which every equivalent isolated source line was safely costed.
- No pantry deduction, substitutions, cross-retailer splitting, automatic recipe choice, or variable-weight estimation occurs.

## P0.22 risks

The optimizer must model incomplete costs explicitly, avoid favoring recipes with blockers, maintain dimension compatibility, and distinguish package-purchase costs from proportional consumption. Variable-weight coverage and count-to-mass incompatibilities remain important data gaps.
