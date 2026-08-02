# Maxi Pilot Configuration

## Selected store

The P0.15 pilot uses **Maxi Montréal Masson**, 2535, rue Masson, Montréal, QC H1Y 1V7, Canada. Its stable SousChef identifiers are `RETAILER_MAXI` and `STORE_MAXI_001`.

The repository did not previously identify a Maxi location. This store is therefore a pilot assumption: it is a real Maxi location in Montréal and gives later collection work one explicit, reproducible store context.

## Address source

The street address and store name were checked against the Maxi website, which identifies “Maxi Montréal Masson” at 2535, rue Masson, Montréal. The postal code H1Y 1V7 and complete address were cross-checked against Yellow Pages and Apple Maps on 2026-08-01.

Sources:

- https://www.maxi.ca/
- https://www.yellowpages.ca/bus/Quebec/Montreal/Maxi/6843365.html
- https://maps.apple.com/place?place-id=I8C55FD24133A29D3

## Locale and later use

The store uses timezone `America/Montreal`, currency `CAD`, and language `fr-CA`. Later product or price records should reference `STORE_MAXI_001` as their store context and `RETAILER_MAXI` as their retailer. P0.15 contains no product, price, inventory, promotion, or availability claims.

## Null fields, assumptions, and limitations

`external_store_id` is intentionally null because no verified retailer-internal identifier was available and one must not be inferred. `data_source` is `manual` because the location was configured from manually verified public address sources without scraping or automated collection.

The configuration establishes identity and locale metadata only. It does not assert current inventory, pricing, promotions, delivery, pickup, parking, opening hours, or any other store capability. The store address may change after the verification date and should be rechecked before later collection work begins.
