# Prototype Ralph State

## Queue

- PT1
- PT2
- PT3
- PT4
- PT5
- PT6
- PT7
- PT8
- PT9
- PT10
- PT11

## Current task

PT3

## Completed

- P2.1 DONE at `eb93699`: acquisition architecture.
- P2.2 DONE at `f971b19377b09096a501acfa40da15c4baccceb3`: generic recipe extractor.
- P2.3 DONE at `4b802848dd19b1ef9edfee3a87d9cc4e8ea16835`: Ricardo adapter.
- P2.4 DONE at `a158e0ab4f7b3c05bebc8ab77fd93a9acc1707e1`: reviewed Ricardo fixture corpus.
- PT1 DONE in implementation commit `Complete offline Ricardo acquisition proof`: offline Ricardo orchestration audit over all 12 reviewed fixtures.
- PT2 DONE in implementation commit `Build minimum viable Maxi prototype catalogue`: offline Maxi prototype catalogue and credibility audit.
- Epic 0 P0.1–P0.23 remain DONE and reusable by the prototype.

## Human approvals

LIVE_NETWORK_ACQUISITION = NOT_APPROVED

## Stop conditions

- missing task specification
- unmet dependency
- failed verification
- dirty unrelated worktree
- required live network access without approval
- unsafe or ambiguous external-source behavior
- queue empty

## Last verified commit

This implementation commit: `Build minimum viable Maxi prototype catalogue`

## Last outcome

PT2 built the offline Maxi prototype catalogue without live network access or fixture refresh. Evidence: `scripts/tests/test_maxi_prototype_catalogue.py` 11 passed; `scripts/audit_maxi_pilot_prices.py`, `scripts/audit_ingredient_product_mappings.py`, `scripts/audit_pilot_recipe_costs.py`, `scripts/audit_pilot_shopping_lists.py`, and `scripts/build_maxi_prototype_catalogue.py` passed. The PT2 audit records 20 reused Maxi products/prices, integer-cent price projection, explicit blockers for prototype subset `RICARDO_0009`, and `maxi_alone_credible_for_pt3_skip = false` because there are zero complete Maxi recipe costs. Full suite, compile check, and `git diff --check` passed. PT3 is the next eligible task.
