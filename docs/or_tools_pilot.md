# P0.22 pantry-aware OR-Tools meal-plan pilot

This pilot uses OR-Tools 9.14.6206 CP-SAT to select exactly three distinct recipes from the ten Ricardo candidates at one retailer. Super C is selected using normal purchases only: six recipes have known normal-purchase cost contributions versus one at Maxi, and Super C has 93 unresolved normal-purchase blockers versus 98 at Maxi. Pantry-check counts do not influence retailer selection.

## Model and hard constraints

Each candidate has a binary `recipe_selected[recipe_id]` variable. Hard constraints enforce exactly three recipes, distinct valid candidate IDs, fixed retailer/store scope, exclusions, maximum optimization budget, maximum unresolved normal-purchase blockers, and minimum recipes with known normal-purchase cost contributions. Constraints are never relaxed.

Inputs and outputs use sorted recipe IDs. CP-SAT runs with one search worker and random seed 220. A binary lexical recipe-ID rank is the final deterministic tie-breaker.

## Cost and pantry policy

The configured penalty is CAD 10.00 per unresolved `NORMAL_PURCHASE` blocker:

`optimization cost = known normal-purchase cost + normal blocker count × CAD 10.00`

Optimization cost is a conservative ranking value, not a checkout total. A missing known component may be represented as CAD 0.00 only because no safe amount is known; its unresolved normal blockers still produce a positive optimization cost.

`AUTOMATIC_PANTRY_CHECK` ingredients add no package cost, blocker, or penalty. They remain visible with unknown pantry state and a quantity-verification message. `CONDITIONAL_PANTRY_CHECK` ingredients also add no base cost, blocker, or penalty while state is `PANTRY_STATE_UNKNOWN`; their message states that purchase may be required if stock is insufficient. Pantry monetary fields are null, never zero, and no pantry item is described as available or free.

Red wine remains a `NORMAL_PURCHASE`, has `age_restricted = true`, and receives ordinary blocker treatment because no compliant pilot product or price exists. It is never converted to a pantry check, assigned a zero cost, substituted, or connected to a purchasing action.

## Objective modes

- `CHEAPEST`: minimize total optimization cost.
- `LOWEST_UNCERTAINTY`: lexicographically minimize normal blockers, uncertainty penalty, known cost, and recipe-ID rank.
- `BALANCED`: minimize `50 × normalized optimization cost + 30 × normal blockers + 20 × category concentration`.

Category concentration is `sum(max(selected count in category - 1, 0))` using source `recipe_category`. Pantry-check count is not an objective term. BALANCED does not represent nutrition, carbon, cuisine quality, or personal preference.

## Generated plans

All three modes prove recipes `RICARDO_0002`, `RICARDO_0006`, and `RICARDO_0009` optimal. Their combined known cost is CAD 16.15, with 19 normal-purchase blockers, CAD 190.00 uncertainty penalty, and CAD 206.15 optimization cost. The plan preserves seven automatic pantry source requirements and two conditional pantry source requirements; compatible quantities are merged in separate plan sections. The selected set contains no age-restricted requirement, while forced-selection tests and candidate auditing verify that red-wine metadata and its explicit blocker are preserved whenever a wine recipe is selected.

## Status, infeasibility, and limitations

Statuses are `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `INVALID`, and `ERROR`; only a CP-SAT proof is labeled optimal. Test-only low-budget, blocker-cap, minimum-costed-recipe, and excessive-exclusion configurations remain infeasible with identified conflicts.

This prototype sums isolated known recipe costs. It does not optimize merged baskets, calendar days, inventory quantities, leftovers across weeks, nutrition, carbon, guests, delivery, substitutions, or multiple retailers. P0.23 manual validation should assess the blocker penalty, the usefulness of identical selections across the three current objectives, pantry verification burden, and the adequacy of isolated costs before production solver design.
