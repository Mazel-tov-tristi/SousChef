# Offline acquisition pipeline (PT5)

PT5 composes the existing fixture-only Ricardo adapter with committed Maxi and Super C pilot retailer datasets. The command performs no public HTTP, fixture refresh, authentication, cookie use, scraping, or source mutation.

- Command: `python scripts/build_offline_acquisition_pipeline.py --mode fixture`
- Output: `data/pilots/offline_acquisition_records.json`
- Audit: `data/pilots/offline_acquisition_audit.json`
- Acquisition records: 94
- Persistable recipes: 7
- Stores/products/prices: 2/40/40
- Blockers reported: 9

The output contract is intentionally persistence-facing. PT6 can load the normalized `domain_records` section for Recipe, RecipeIngredient, Retailer, Store, Product, and PriceObservation rows, while PT7 remains responsible for durable IngredientProductMatch records.
