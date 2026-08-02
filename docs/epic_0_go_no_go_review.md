# Epic 0 Go / No-Go review

## Decision: CONDITIONAL_GO

Epic 0 demonstrates the SousChef concept end to end. Ten real recipe records flow through conservative ingredient parsing, exact canonical matching, two retailer datasets, safe costing, merged shopping needs, pantry-aware handling, and deterministic OR-Tools selection. All 376 tests and every current audit invariant pass, and no implementation defect was found.

The condition is data completeness, not architecture. Only 55 of 134 ingredient lines (41.04%) match the deliberately limited 20-ingredient dictionary. As a result, every shopping basket contains unresolved normal purchases, known totals are partial, variable-weight and strict-unit cases remain blocked, and no result can be represented as a complete checkout price. Point-in-time prices and store context also do not establish inventory availability.

The three objectives selecting the same recipes is a `VALID_DATA_RESULT`. Their formulas are distinct and focused counterfactual tests demonstrate distinct behavior, but the current CAD 10 blocker penalty and sparse cost coverage cause `RICARDO_0002`, `RICARDO_0006`, and `RICARDO_0009` to dominate all three modes.

## Conditions before costs are presented as complete

- Increase evidence-reviewed canonical and normal-purchase product/price coverage.
- Preserve exact matching, null unknown money, explicit blockers, and source lineage while coverage grows.
- Define evidence-backed handling for strict unit incompatibilities and variable-weight products.
- Add interactive conditional-pantry state and quantities before claiming pantry-adjusted checkout totals.
- Refresh retailer prices and store context, and distinguish price evidence from inventory availability.
- Add a compliant regulated-product workflow before wine can be costed or purchased.
- Reassess objective differentiation after candidate costs and blockers become substantially more complete.
- Add CI in its own roadmap task; do not treat local passing tests as CI coverage.

Nutrition, carbon, guests, leftover scheduling, pantry quantities, and calendar scheduling remain explicitly outside the Epic 0 pilot. They are not reasons to reject the architecture and must not be implied as implemented.

P0.23 is complete. This decision authorizes proceeding to the next explicitly approved roadmap task; it does not start Epic 1.
