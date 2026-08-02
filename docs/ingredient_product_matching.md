# Ingredient-product matching

P0.19 links the 20 pilot canonical ingredients to the 40 selected Maxi and Super C products. It validates grocery identity and package-costing readiness; it does not calculate recipe costs, aggregate shopping lists, or compare retailers.

## Matching model

The product record's `canonical_id` is authoritative. A valid reference produces `MATCHED` with `EXACT_CANONICAL_REFERENCE` and confidence `1.0`. Product names are retained for display but are never fuzzy-matched or used to override a valid reference. No aliases were added.

Identity matching is separate from costing readiness. A product may remain `MATCHED` while `eligible_for_costing` is false. Fixed packages are ready only when the normalized unit is `g`, `ml`, or `unit`, the quantity is positive, and a positive current CAD price exists.

## Variable weight and coverage

Variable-weight products remain identity matches but are marked `VARIABLE_WEIGHT` and are not package-costing ready. Their null normalized totals are preserved. The four blockers are Maxi zucchini, Super C garlic, Super C zucchini, and Super C chicken breasts. Maxi chicken has a fixed source quantity of 420 g and is ready.

Each retailer evaluates 20 products and covers the same 19 canonical ingredients. Red wine remains unmapped because restricted alcohol products are absent. Each retailer's two egg products remain distinct valid product options.

Mappings use canonical ID, retailer ID, then product ID ordering. JSON uses UTF-8, two-space indentation, and one trailing newline, so regeneration is byte-identical.

## Run

```powershell
$python = "$env:LocalAppData\Programs\Python\Python312\python.exe"
& $python scripts/map_ingredients_to_products.py
& $python scripts/audit_ingredient_product_mappings.py
& $python -m pytest scripts/tests/test_ingredient_product_matching.py
```

The audit checks counts, references, currency and store validity, restricted-product absence, duplicate eggs, variable-weight handling, fixed-package readiness, deterministic regeneration, and source preservation.
