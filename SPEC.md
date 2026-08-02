# SousChef Specification

Placeholder for the product specification. The full specification will be defined in roadmap task P0.4.

## Ingredient purchasing policy

Every canonical ingredient is classified as `AUTOMATIC_PANTRY_CHECK`, `CONDITIONAL_PANTRY_CHECK`, or `NORMAL_PURCHASE`. Automatic pantry staples and conditional items with unknown pantry state remain visible in a weekly pantry-check section but are excluded from the default purchase total. Their excluded monetary fields are null, never zero, and the user must verify available quantity. Future pantry overrides may mark conditional items `PANTRY_AVAILABLE` or `PURCHASE_REQUIRED`; only the latter enters normal package costing.

Regulated ingredients retain explicit metadata independently of pantry policy. Red wine remains an included `NORMAL_PURCHASE` recipe requirement with `age_restricted = true`. It may be costed from a compliant public price, but currently remains an explicit blocker because the pilot has no compliant wine product and price fixture. Future purchasing actions require lawful account and retailer controls.
