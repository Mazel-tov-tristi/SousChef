# Super C Pilot Configuration

## Selected store

The P0.16 pilot uses **Super C - Marché St-Jacques**, 2035, rue Atateken, Montréal, QC H2L 3L9, Canada. Its stable SousChef identifiers are `RETAILER_SUPER_C` and `STORE_SUPER_C_001`.

The official Super C store page was the authoritative address source. Apple Maps was used as a secondary cross-check on 2026-08-01.

Sources:

- https://www.superc.ca/trouver-une-epicerie/6141
- https://maps.apple.com/place?place-id=IB77FB305FC2860EB

## Selection rationale and geographic context

The repository did not previously select a Super C location. Marché St-Jacques was chosen as a real central-Montréal store reasonably near the existing Maxi Montréal Masson pilot. Keeping both pilots in Montréal makes their later price contexts more geographically meaningful without claiming that neighbourhood-level market conditions are identical.

## Locale and later use

The store uses timezone `America/Montreal`, currency `CAD`, and language `fr-CA`. Later Super C price records should reference `STORE_SUPER_C_001` as their store context and `RETAILER_SUPER_C` as their retailer.

## Null fields, assumptions, and limitations

`external_store_id` is intentionally null because no retailer-internal identifier was verified and none was inferred. `data_source` is `manual` because this identity configuration was entered from manually verified public address sources.

The configuration contains no product or price data and makes no claim about inventory, promotions, product availability, pickup, delivery, opening hours, or other store capabilities. The address should be rechecked before later collection work because public store information can change.
