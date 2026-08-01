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

P0.1 Create repository â€” DONE

P0.2 Create the pilot recipe dataset - DONE

P0.3 Add VISION.md - DONE

P0.4 Add SPEC.md - DONE

P0.5 Add CLAUDE.md - DONE

P0.6 Add DECISIONS.md - DONE

P0.7 Select and define 20 canonical pilot ingredients - DONE

P0.8 Configure CI

P0.9 Select 10 Ricardo recipes

P0.10 Inspect structured recipe data

P0.11 Build recipe importer

P0.12 Normalize units

P0.13 Normalize ingredients

P0.14 Create canonical ingredient dictionary

P0.15 Configure Maxi pilot

P0.16 Configure Super C pilot

P0.17 Import 20 Maxi prices

P0.18 Import 20 Super C prices

P0.19 Match ingredients to products

P0.20 Compute recipe cost

P0.21 Merge shopping list

P0.22 First OR-Tools prototype

P0.23 Manual validation

Go / No-Go Review

------------------------------------------------------------------------

# Epic 1 --- Infrastructure

Goal: Production-ready foundation.

Tasks

P1.1 FastAPI

P1.2 PostgreSQL

P1.3 Alembic

P1.4 Docker

P1.5 Next.js

P1.6 TypeScript

P1.7 Tailwind

P1.8 Authentication

P1.9 Logging

P1.10 GitHub Actions

Milestone: Local development environment fully operational.

------------------------------------------------------------------------

# Epic 2 --- Database

Tasks

P2.1 Users

P2.2 Preferences

P2.3 Recipes

P2.4 Ingredients

P2.5 Recipe Ingredients

P2.6 Stores

P2.7 Products

P2.8 Prices

P2.9 Pantry

P2.10 Weekly Plans

P2.11 Guest Events

P2.12 Nutrition Targets

Milestone: Complete domain model.

------------------------------------------------------------------------

# Epic 3 --- Recipe Engine

Tasks

Import

Scaling

Difficulty

Protein classification

Cuisine tags

Bayesian rating

Recipe validation

Milestone: Reliable recipe catalog.

------------------------------------------------------------------------

# Epic 4 --- Grocery Pricing

Tasks

Price ingestion

Promotion handling

Historical prices

Confidence scoring

Product matching

Package sizing

Milestone: Reliable pricing engine.

------------------------------------------------------------------------

# Epic 5 --- Shopping Engine

Tasks

Ingredient aggregation

Pantry deduction

Package calculation

Store grouping

Shopping list export

Cost recalculation

Milestone: Complete grocery list generation.

------------------------------------------------------------------------

# Epic 6 --- Optimization

Tasks

Budget constraint

Maximum stores

Guest events

Leftover constraints

Protein frequencies

Nutrition constraints

Carbon score

Objective weights

Three alternative plans

Explainability

Milestone: Production optimization engine.

------------------------------------------------------------------------

# Epic 7 --- User Experience

Tasks

Profile

Weekly planner

Constraint editor

Compare plans

Shopping list

Plan explanation

History

Dashboard

Milestone: Complete MVP interface.

------------------------------------------------------------------------

# Epic 8 --- Intelligence

Tasks

Feedback

Personalization

Recommendation ranking

Recipe learning

Milestone: Adaptive recommendations.

------------------------------------------------------------------------

# Epic 9 --- Delivery

Tasks

Retail cart export

Delivery adapters

Future integrations

Milestone: External integrations ready.

------------------------------------------------------------------------

# Epic 10 --- Production

Tasks

Monitoring

Performance

Security

Backups

Beta program

Documentation

Release candidate

Milestone: Public MVP release.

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
