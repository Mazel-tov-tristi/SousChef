# ROADMAP_v3.md

# SousChef --- Master Development Roadmap

## Principles

-   One task at a time.
-   Every task must be independently testable.
-   No implementation starts until dependencies are DONE.
-   Every task finishes with documentation and tests.

Status values:

-   TODO
-   IN_PROGRESS
-   DONE
-   BLOCKED

------------------------------------------------------------------------

# Epic 0 --- Project Bootstrap

## Goal

Validate the complete concept before building the production
application.

### Milestone

Demonstrate the full pipeline:

Recipe → Ingredients → Products → Prices → Grocery List → Optimizer

### Tasks

P0.1 Create repository — DONE

P0.2 Create the pilot recipe dataset — DONE

P0.3 Add VISION.md — DONE

P0.4 Add SPEC.md — DONE

P0.5 Add CLAUDE.md — DONE

P0.6 Add DECISIONS.md — DONE

P0.7 Configure Git — DONE

P0.8 Configure CI — DONE

CI note: P0.8 provides the minimal pilot verification baseline. Production
workflow expansion remains TODO under P12.1 Expanded GitHub Actions (formerly
P1.10).

P0.9 Select 10 Ricardo recipes — DONE

P0.10 Inspect structured recipe data — DONE

P0.11 Build recipe importer — DONE

P0.12 Normalize units — DONE

P0.13 Normalize ingredients — DONE

P0.14 Create canonical ingredient dictionary — DONE

P0.15 Configure Maxi pilot — DONE

P0.16 Configure Super C pilot — DONE

P0.17 Import 20 Maxi prices — DONE

P0.18 Import 20 Super C prices — DONE

P0.19 Match ingredients to products — DONE

P0.20 Compute recipe cost — DONE

P0.21 Merge shopping list — DONE

Maintenance note: P0.20 and P0.21 generated outputs were revised to apply the pantry-purchasing policy while both tasks remain DONE.

P0.22 First OR-Tools prototype — DONE

P0.23 Manual validation — DONE

Reconciliation note: Earlier implementation prompts used temporary task
numbers. The statuses above map completed repository work to the official
ROADMAP_v3 numbering; historical commits and implementation filenames remain
unchanged.

Go / No-Go Review: **CONDITIONAL_GO** — the complete Epic 0 pipeline is demonstrated, but low canonical coverage and unresolved normal-purchase blockers mean pilot costs remain partial and must not be presented as complete checkout totals.

------------------------------------------------------------------------

# Epic 1 --- Minimal Backend Foundation

Goal: Establish the smallest backend foundation needed for acquisition work.

Tasks

P1.1 FastAPI — DONE

Foundation note: P1.1 provides the versioned FastAPI application, typed settings,
and dependency-free health endpoints. Database and domain APIs remain TODO.

P1.2 PostgreSQL — DONE

Verification note: Real PostgreSQL 18.4 connectivity, async connection and
session execution, readiness, failure handling, and resource disposal passed.

P1.3 Alembic — DONE

Verification note: Async Alembic migration infrastructure and one empty baseline
revision were verified through upgrade, downgrade, and re-upgrade against real
PostgreSQL 18.4 without creating domain tables.

P1.4 Minimal Docker environment — BLOCKED

Implementation note: The local Compose configuration connects FastAPI,
PostgreSQL, and Alembic, but real lifecycle verification is blocked because
Docker is not installed on the verification machine. P1.4 must not be marked
DONE until build, health, migration, persistence, and clean-volume checks pass.

P1.5 Structured logging — TODO

Milestone: Minimal backend capable of running data-acquisition jobs and storing
results.

------------------------------------------------------------------------

# Epic 2 --- Live Data Acquisition Validation

Tasks

P2.1 Define acquisition architecture — DONE

Architecture note: Typed contracts, fixture/live boundaries, provenance,
deterministic hashing, snapshot metadata, and compliance rules now define the
foundation for later source adapters.

P2.2 Build generic recipe structured-data extractor — DONE

Extractor note: Generic fixture-only schema.org Recipe JSON-LD extraction now
supports HTML, raw JSON-LD objects and arrays, @graph containers, deterministic
candidate selection, stable IDs, controlled statuses, and no-network execution.

P2.3 Build Ricardo recipe adapter — DONE

Adapter note: P2.3 adds a fixture-only Ricardo recipe adapter that uses the
generic structured-data extractor first, preserves reviewed recipe source
evidence, rejects LIVE mode without network access, and keeps P2.4 fixture audit
work deferred.

P2.4 Add recipe extraction fixtures — DONE

Fixture note: P2.4 provides the reviewed offline Ricardo fixture corpus,
deterministic manifest, corpus tests, audit script, and maintenance
documentation. The corpus uses committed local evidence only and does not add
live acquisition or P2.5 audit orchestration.

P2.5 Audit recipe acquisition — TODO

P2.6 Build Maxi store and catalogue adapter — TODO

P2.7 Build Maxi product and price acquisition — TODO

P2.8 Add Maxi fixtures and audits — TODO

P2.9 Build Super C store and catalogue adapter — TODO

P2.10 Build Super C product and price acquisition — TODO

P2.11 Add Super C fixtures and audits — TODO

P2.12 Add HTTP request policy, rate limiting, retries, and caching — TODO

P2.13 Add source snapshots and structural change detection — TODO

P2.14 Add end-to-end acquisition command — TODO

P2.15 Perform manual acquisition validation — TODO

Milestone: Recipes, products, and prices can be collected reproducibly from
supported public sources.

Acquisition principles:

-   Use public pages and structured data only.
-   Respect site terms, robots rules where applicable, and reasonable request
    rates.
-   Do not bypass authentication, age gates, CAPTCHAs, or anti-bot controls.
-   Do not fabricate missing data.
-   Prefer JSON-LD Recipe extraction when available.
-   Use source-specific adapters only when generic extraction is insufficient.
-   Preserve raw source snapshots for debugging and change detection.
-   Tests should prefer committed fixtures over live network calls.
-   Live checks must be bounded and explicitly separated from deterministic
    tests.
-   Unsupported pages must return an explicit unsupported or extraction-failed
    status.

------------------------------------------------------------------------

# Epic 3 --- Data Normalization and Persistence

Tasks

P3.1 Users — TODO

P3.2 Preferences — TODO

P3.3 Recipes — TODO

P3.4 Ingredients — TODO

P3.5 Recipe Ingredients — TODO

P3.6 Stores — TODO

P3.7 Products — TODO

P3.8 Prices — TODO

P3.9 Pantry — TODO

P3.10 Weekly Plans — TODO

P3.11 Guest Events — TODO

P3.12 Nutrition Targets — TODO

P3.13 Import acquisition data into PostgreSQL — TODO

P3.14 Data integrity and persistence audits — TODO

Milestone: Complete domain model populated from validated acquisition data.

Task-level specifications will define exact schemas, constraints, migrations,
and relationships; this roadmap does not invent them.

------------------------------------------------------------------------

# Epic 4 --- Recipe Engine

Tasks

P4.1 Import normalized recipes — TODO

P4.2 Recipe scaling — TODO

P4.3 Difficulty classification — TODO

P4.4 Protein classification — TODO

P4.5 Cuisine tags — TODO

P4.6 Bayesian rating — TODO

P4.7 Recipe validation — TODO

Milestone: Reliable normalized recipe catalog.

------------------------------------------------------------------------

# Epic 5 --- Grocery Pricing

Tasks

P5.1 Price ingestion into the domain model — TODO

P5.2 Promotion handling — TODO

P5.3 Historical price observations — TODO

P5.4 Price confidence scoring — TODO

P5.5 Product matching — TODO

P5.6 Package sizing and unit-price calculation — TODO

P5.7 Variable-weight handling — TODO

Milestone: Reliable and explainable pricing engine.

------------------------------------------------------------------------

# Epic 6 --- Shopping Engine

Tasks

P6.1 Ingredient aggregation — TODO

P6.2 Pantry deduction — TODO

P6.3 Package calculation — TODO

P6.4 Store grouping — TODO

P6.5 Shopping-list export — TODO

P6.6 Cost recalculation — TODO

P6.7 Regulated-item handling — TODO

Milestone: Complete grocery-list generation.

------------------------------------------------------------------------

# Epic 7 --- Optimization

Tasks

P7.1 Budget constraint — TODO

P7.2 Maximum stores — TODO

P7.3 Guest events — TODO

P7.4 Leftover constraints — TODO

P7.5 Protein frequencies — TODO

P7.6 Nutrition constraints — TODO

P7.7 Carbon score — TODO

P7.8 Objective weights — TODO

P7.9 Three alternative plans — TODO

P7.10 Explainability — TODO

Milestone: Production optimization engine.

------------------------------------------------------------------------

# Epic 8 --- Planning API

Tasks

P8.1 Recipe API — TODO

P8.2 Store API — TODO

P8.3 Product API — TODO

P8.4 Price API — TODO

P8.5 Pantry API — TODO

P8.6 Weekly-plan API — TODO

P8.7 Shopping-list API — TODO

P8.8 Optimizer integration — TODO

P8.9 Acquisition-job API — TODO

P8.10 API authorization boundaries — TODO

Milestone: Complete backend workflow available through versioned APIs.

The authorization-boundary task reserves integration points for later
authentication work; it does not implement authentication in this epic.

------------------------------------------------------------------------

# Epic 9 --- User Application

Tasks

P9.1 Next.js foundation — TODO

P9.2 TypeScript configuration — TODO

P9.3 Tailwind design system — TODO

P9.4 Authentication — TODO

P9.5 User onboarding — TODO

P9.6 Profile and preferences — TODO

P9.7 Pantry interface — TODO

P9.8 Weekly planner — TODO

P9.9 Constraint editor — TODO

P9.10 Compare plans — TODO

P9.11 Shopping-list interface — TODO

P9.12 Price and uncertainty presentation — TODO

P9.13 Plan explanation — TODO

P9.14 History and dashboard — TODO

P9.15 End-to-end user validation — TODO

Milestone: Functional user-facing SousChef application.

------------------------------------------------------------------------

# Epic 10 --- Intelligence

Tasks

P10.1 Feedback capture — TODO

P10.2 Personalization — TODO

P10.3 Recommendation ranking — TODO

P10.4 Recipe preference learning — TODO

Milestone: Adaptive recommendations.

------------------------------------------------------------------------

# Epic 11 --- External Integrations

Tasks

P11.1 Retail cart export — TODO

P11.2 Delivery adapters — TODO

P11.3 Future retailer integrations — TODO

Milestone: External integrations ready.

------------------------------------------------------------------------

# Epic 12 --- Production

Tasks

P12.1 Expanded GitHub Actions — TODO

P12.2 Scheduled acquisition jobs — TODO

P12.3 Monitoring and alerts — TODO

P12.4 Performance testing — TODO

P12.5 Security review — TODO

P12.6 Backups and recovery — TODO

P12.7 Deployment configuration — TODO

P12.8 Beta program — TODO

P12.9 Production documentation — TODO

P12.10 Release candidate — TODO

Milestone: Public MVP release.

------------------------------------------------------------------------

## Dependencies

-   P1.3 depends on P1.2.
-   P1.4 depends on P1.1 and P1.2.
-   P1.5 depends on P1.1.
-   Epic 2 may begin after P1.3 is DONE.
-   P1.4 Docker is recommended for reproducible local operation but does not
    block fixture-based acquisition development.
-   P1.5 structured logging must be completed no later than P2.12, before
    production-like request retries, rate limiting, caching, and scheduled
    acquisition behavior.
-   Epic 3 begins only after P2.15 manual acquisition validation reaches GO or
    CONDITIONAL_GO.
-   Planning and pricing engines must use persisted normalized data, not direct
    scraping inside request handlers.
-   The user application begins only after the required planning APIs exist.

------------------------------------------------------------------------

## Standard Task Template

Every task must include:

-   Objective
-   User Story
-   Dependencies
-   Deliverables
-   Acceptance Criteria
-   Tests
-   Out of Scope
-   Complexity
-   Status

No task is considered DONE until all acceptance criteria and tests pass.

Roadmap task titles define scope and ordering; implementation details are
supplied through task-specific specifications before work begins.
