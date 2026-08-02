# Epic 0 manual validation (P0.23)

Validated on 2026-08-01 against commit `ea0c3b967b157f198937810a661f65eb1acdbc74`.

## Outcome

The complete pilot pipeline runs from ten imported recipes through conservative parsing, exact canonical matching, retailer products and prices, isolated recipe costing, merged shopping lists, pantry checks, and optimal OR-Tools plans. No implementation defect or audit-invariant violation was found. The result is **CONDITIONAL_GO**: the architecture and end-to-end concept work, but 41.04% canonical line coverage and many unresolved normal-purchase requirements mean the reported costs are partial diagnostics, not checkout totals.

## Evidence and method

The review covered the project instructions, all pilot documentation and audit artifacts, generated recipe-cost, shopping-list, and plan outputs, the focused tests, and Git history through P0.22. The full 376-test suite passed. Every current parsing, canonical, price, mapping, costing, shopping-list, and optimizer audit passed. Deterministic generators and audits were rerun twice and their tracked output hashes remained identical.

### Pipeline integrity

| Stage | Manual result | Evidence |
|---|---|---|
| Recipe ingestion | PASS | Exactly 10 `RICARDO_0001` through `RICARDO_0010` records; 10 nonempty source URLs; every ingredient array nonempty; imported records contain no image or instruction field; no pilot image files exist. Sample import is byte-deterministic. |
| Ingredient parsing | PASS | Exactly 134 records: 114 parsed + 1 partial + 8 ambiguous + 11 unsupported + 0 invalid. Original text and line identity are retained. Missing quantities and unsupported units remain warnings; parenthetical equivalents are not silently substituted. |
| Canonical ingredients | PASS | Exactly 20 stable IDs, each with English/French names. Aliases are collision-free. Exact deterministic matching covers 55/134 lines; all 79 unmatched lines remain explicit. |
| Stores, products, prices | PASS | One Maxi and one Super C pilot store; 20 products and 20 CAD price observations per retailer. Source URLs and timezone-aware observation timestamps are present. No inventory assertion or downloaded image exists. Restricted products were not fabricated. |
| Product mappings | PASS | All 40 products are evaluated exactly once and map to one canonical ingredient. Four variable-weight records remain explicit and have no invented fixed total. Costing readiness follows package/price evidence. Red wine has no product or price. |
| Recipe costing | PASS | All 268 retailer-line evaluations are present. Safe exact-unit calculations, blockers, optional lines, pantry checks, and totals satisfy all 34 costing invariants. |
| Merged lists | PASS | All three scenarios exist for both retailers. Source lineage, post-aggregation rounding, packages, leftovers, costs, pantry handling, blockers, and comparable-only savings satisfy all 42 invariants. |
| OR-Tools plans | PASS | All three Super C plans contain three distinct valid recipes, satisfy every hard constraint, report `OPTIMAL`, and regenerate identically. |

### Pantry policy

Every canonical ingredient has exactly one policy:

- Automatic pantry checks: olive oil, vegetable oil, curry powder, garam masala, bay leaf, cornstarch, sugar, all-purpose flour.
- Conditional pantry checks: tomato paste, butter, chicken broth.
- Normal purchases: garlic, bell pepper, onion, red wine, carrot, cilantro, egg, zucchini, chicken.

All pantry monetary fields are null, never zero. Checks remain visible with `PANTRY_STATE_UNKNOWN`; none is described as available. They create no package or normal blocker and add no optimizer penalty. Red wine remains a normal purchase, is age restricted, and is explicitly blocked because no compliant product exists. Garlic cloves match fresh garlic and remain a normal purchase.

## Manual calculation checks

Monetary calculations use exact decimal inputs and `ROUND_HALF_UP` to two places.

1. Super C, RICARDO_0002 bell pepper: requirement 1 unit, package 2 units at CAD 5.99. Consumed cost is `1 / 2 × 5.99 = 2.995`, rounded to CAD 3.00. Purchase cost is `ceil(1 / 2) × 5.99 = 5.99`.
2. Maxi, RICARDO_0009 egg: requirement 1 unit, package 12 units at CAD 4.17. Consumed cost is `1 / 12 × 4.17 = 0.3475`, rounded to CAD 0.35. Purchase cost is `ceil(1 / 12) × 4.17 = 4.17`.
3. Super C, RICARDO_0008 bell peppers: requirement 2 units, package 2 units at CAD 5.99. Consumed and purchase costs are both CAD 5.99.

The reviewed recipes also represent pantry and blocker behavior. RICARDO_0006 retains four automatic and one conditional pantry source requirements with null costs. RICARDO_0001 retains its variable-weight zucchini requirement with null package quantity and cost. Optional requirements are separate, blocked lines are null rather than zero, and each recipe total equals the included costed records.

### Merged shopping calculations

All six retailer/scenario outputs were inspected. Three representative aggregations were recalculated:

1. Super C SCENARIO_002 bell peppers: `1 + 1 + 1 = 3` units. Packaging is rounded after aggregation: `ceil(3 / 2) = 2` packages, 4 units purchased, 1 leftover, and `2 × 5.99 = CAD 11.98`. The comparable isolated cost was CAD 17.97, so known savings are CAD 5.99.
2. Super C SCENARIO_001 bell peppers: 2 units require one 2-unit package, 2 purchased, 0 leftover, CAD 5.99.
3. Maxi SCENARIO_003 eggs: 1 unit requires one 12-unit package, 12 purchased, 11 leftover, CAD 4.17.

Super C SCENARIO_003 also independently reproduces the one-pepper package (2 purchased, 1 leftover, CAD 5.99) and egg package above, totalling CAD 10.16. Pantry groups have null package fields and costs. Blocked groups remain visible. Savings exclude pantry and any non-equivalent or blocked requirement.

## Optimizer validation

`PLAN_CHEAPEST`, `PLAN_LOWEST_UNCERTAINTY`, and `PLAN_BALANCED` all select `RICARDO_0002`, `RICARDO_0006`, and `RICARDO_0009` at `RETAILER_SUPER_C` / `STORE_SUPER_C_001`. Each result has:

- known purchase cost CAD 16.15;
- 19 normal-purchase blockers;
- penalty `19 × CAD 10.00 = CAD 190.00`;
- optimization cost `CAD 16.15 + CAD 190.00 = CAD 206.15`;
- seven automatic and two conditional pantry source checks, with no pantry penalty;
- all hard constraints satisfied without relaxation;
- CP-SAT status `OPTIMAL`, seed 220, and one search worker.

The selected set has no wine, but candidate auditing and a forced-wine counterfactual preserve wine as an age-restricted `NO_PRODUCT_MATCH` normal blocker with null cost.

### Same-plan classification

The same-plan result is **VALID_DATA_RESULT**. CHEAPEST is dominated by the CAD 10 blocker penalty, LOWEST_UNCERTAINTY directly minimizes blocker count before known cost, and BALANCED heavily includes normalized optimization cost plus blocker count. On the current sparse inputs, the selected set has the best feasible combination under all three. This is not an implementation defect or objective-configuration failure: focused synthetic tests demonstrate that LOWEST_UNCERTAINTY can reject a cheaper blocked candidate and BALANCED can choose category diversity. It is nevertheless a pilot-quality limitation because sparse coverage makes blocker count dominate and leaves little meaningful trade-off data.

### Counterfactuals

| Check | Result |
|---|---|
| Exclude selected RICARDO_0002 | `OPTIMAL`; changed to RICARDO_0005, RICARDO_0006, RICARDO_0009; CAD 220.16 optimization cost. |
| Tighten blocker cap from 30 to 18 | `INFEASIBLE`; hard constraints not relaxed. |
| Set maximum optimization budget to CAD 1.00 | `INFEASIBLE`; hard constraints not relaxed. |
| Force wine recipe RICARDO_0005 | `OPTIMAL`; wine remains age restricted, `NORMAL_PURCHASE`, `NO_PRODUCT_MATCH`, null cost; plan has one restricted item. |
| Pantry-heavy behavior | RICARDO_0006 has five pantry checks but its penalty is exactly its seven normal blockers × CAD 10; synthetic BALANCED coverage confirms pantry count is not an objective term. |
| Deterministic tie | Four equal synthetic candidates select R1/R2/R3 in both forward and reverse input order. |

## Findings

No CRITICAL or HIGH finding and no implementation defect was found.

- `P0.23-F01` — MEDIUM, data coverage: only 55/134 ingredient lines match the 20-item canonical dictionary. Impact: most normal purchase needs cannot be priced. Recommendation: expand reviewed canonical coverage after the pilot decision, without weakening exact matching.
- `P0.23-F02` — MEDIUM, cost completeness: all recipe and shopping results are partial or blocked; isolated known costs are not full checkout totals. Recommendation: present all costs as partial until required normal-purchase coverage is materially improved.
- `P0.23-F03` — MEDIUM, retail evidence: prices are point-in-time snapshots under assumed store context and do not assert inventory. Recommendation: add compliant refresh and availability workflows in a future scoped task.
- `P0.23-F04` — LOW, package costing: strict unit incompatibility and variable-weight products intentionally remain blockers. Recommendation: add evidence-backed conversions or variable-weight handling later; do not infer quantities.
- `P0.23-F05` — LOW, pantry interaction: conditional pantry state is not interactive and pantry quantities are unknown. Recommendation: add explicit user pantry state/quantity input in a future epic.
- `P0.23-F06` — LOW, plan differentiation: all objective modes select one plan because current blocker-heavy data dominates their objective terms. Recommendation: re-evaluate objective usefulness after coverage improves; do not force different plans.
- `P0.23-F07` — OBSERVATION, scope: nutrition, carbon, guests, leftovers, pantry quantities, calendar scheduling, and CI are absent from this pilot. These are roadmap work, not P0.23 defects.
- `P0.23-F08` — OBSERVATION, regulated products: no compliant wine price exists. The explicit blocker is correct and must remain until lawful retailer evidence and controls exist.

## Invariant conclusion

Every completed Epic 0 stage has passing focused tests and audits. Source lineage is intact; unknown money is never represented as zero; pantry cost is null; variable-weight totals are not invented; wine has no fabricated product or price; OR-Tools constraints remain hard; generation is deterministic; and Epic 1 is untouched.
