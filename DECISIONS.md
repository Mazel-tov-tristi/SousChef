# SousChef Decision Log

Placeholder for architectural and product decisions. The decision log will be established in roadmap task P0.6.

## Pantry purchasing policy

SousChef classifies ingredients as automatic pantry checks, conditional pantry checks, or normal purchases.

Pantry-check items remain visible but are excluded from the default purchase total while pantry state is unknown. Excluded costs are null, never zero.

Red wine remains a normal costed recipe ingredient and is marked age restricted. Purchasing actions for regulated products require future lawful account and retailer controls.

## Acquisition-first roadmap priority

Live acquisition validation is prioritized before the complete domain model and user-facing application because source reliability is the primary unresolved product risk.
