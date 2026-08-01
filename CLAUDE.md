# CLAUDE_v2.md

# SousChef Engineering Guide

## Purpose

This document defines how Claude Code must work on SousChef.

## Mandatory workflow

For every task:

1.  Read VISION.md
2.  Read SPEC.md
3.  Read ROADMAP.md
4.  Read DECISIONS.md
5.  Work on ONE task only
6.  State assumptions
7.  Implement the smallest complete solution
8.  Run tests
9.  Report results
10. Update ROADMAP status

## Core principles

-   Respect user constraints before optimization.
-   Never optimize recipes independently.
-   Optimize the complete weekly meal plan.
-   Prefer deterministic code over AI when possible.
-   Keep optimization isolated from API/UI.
-   Never silently invent requirements.

## Product constraints

Always support:

-   Weekly budget
-   Household size
-   Guest events
-   Pantry items
-   Maximum grocery stores
-   Maximum leftover repetitions
-   Protein frequency constraints
-   Dietary restrictions
-   Allergies
-   Nutrition targets (optional)

## Technical stack

Backend: - FastAPI - PostgreSQL - SQLAlchemy - Alembic - OR-Tools -
Pytest

Frontend: - Next.js - TypeScript - Tailwind - React Query

## Coding standards

-   Strong typing
-   Pure optimization functions
-   Tests required
-   Money stored in cents
-   Quantities normalized
-   No hidden substitutions

## Completion checklist

A task is complete only if: - tests pass - acceptance criteria pass - no
unrelated files modified - roadmap updated
# Autonomous Execution Policy

The default behavior is autonomous execution.

Do not stop to ask implementation questions unless absolutely required.

If the requested task is well defined by:

* VISION.md
* SPEC.md
* ROADMAP.md
* DECISIONS.md

then continue without waiting for confirmation.

Use reasonable engineering assumptions.

Document assumptions in the completion report.

Only interrupt execution when one of these conditions is true:

1. The task cannot continue because required information is missing.
2. Two implementations would change the product behavior significantly.
3. A destructive action could delete or overwrite user data.
4. A security-sensitive decision must be made.

Otherwise:

* Decide.
* Implement.
* Test.
* Report.
* Continue.

Do not ask preference questions.

Do not ask style questions.

Do not ask naming questions.

Do not ask organizational questions if the project documents already provide guidance.

Assume the user wants continuous forward progress.
