# P0.22 OR-Tools meal-plan pilot

This pilot uses OR-Tools 9.14.6206 CP-SAT to choose exactly three distinct recipes from the ten Ricardo candidates for one Super C store. Super C was selected because nine recipes have usable known cost, versus eight at Maxi, and its source results contain 110 blocked required lines versus 115 at Maxi.

## Cost policy

Known purchase cost is the sum of safely costed required lines from P0.20. It remains separate from uncertainty. Every blocked required ingredient adds a fixed CAD 10.00 penalty. Therefore:

`optimization_cost = known_purchase_cost + blocked_ingredient_count * CAD 10.00`

Optimization cost is a conservative ranking value, not a predicted checkout total. A recipe with no known cost has a known component of CAD 0.00 only because no safe amount is known; its blockers still give it a positive optimization cost, so missing cost is never treated as a free recipe.

## Model

Each candidate has a binary `recipe_selected[recipe_id]` variable. Hard constraints enforce exactly three selections, retailer/store scope, exclusions, maximum optimization budget, maximum blocked-line count, and minimum recipes having at least one safely costed line. Input and variable ordering are lexical by recipe ID. CP-SAT uses one worker and random seed 220. An exact binary recipe-ID rank is the final tie-breaker.

The objective modes are:

- `CHEAPEST`: minimize total optimization cost.
- `LOWEST_UNCERTAINTY`: lexicographically minimize total blockers, total penalty, and total known cost. Because the per-blocker penalty is constant in this pilot, penalty tracks blockers but remains explicit.
- `BALANCED`: minimize `50 * normalized optimization cost + 30 * blocked ingredient count + 20 * category concentration`. Each recipe cost is normalized to an integer 0–1000 scale against the highest candidate optimization cost. Category concentration is `sum(max(selected count in category - 1, 0))`, using only source `recipe_category` metadata.

All modes then minimize the stable recipe-ID rank. BALANCED does not include nutrition, cuisine, carbon, or difficulty.

## Outputs and explainability

Each result preserves known cost, uncertainty penalty, optimization cost, blocked count, completeness, constraint checks, factual selected-recipe contributions, and controlled reasons for unselected candidates. Valid statuses are `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `INVALID`, and `ERROR`; only CP-SAT's proven-optimal status is reported as `OPTIMAL`.

The audit independently recomputes arithmetic and hard-constraint invariants, re-solves every request, checks a test-only infeasible request, and verifies fixed SHA-256 baselines for P0.20, P0.21, product, and price datasets.

## Assumptions and limitations

- Partial known costs are useful evidence but are not complete baskets.
- Cost completeness is safely costed required lines divided by total required lines.
- Category is the only reliable optional metadata used.
- This prototype does not merge selected recipes into a shared basket; it sums isolated known recipe costs.
- No calendar, leftovers, pantry, nutrition, carbon, substitutions, or cross-retailer decisions are modeled.
- CP-SAT may report `FEASIBLE` if a future limited solve finds a solution without proving optimality; this pilot imposes no time limit and currently proves all production plans optimal.

P0.23 should manually validate whether the fixed blocker penalty produces useful human choices and whether isolated costs are an adequate proxy before any production model is designed.
