# Prototype Queue Specifications

These files are the reviewed execution contracts for the autonomous prototype queue. `.ralph/prototype-state.md` alone selects work; list order does not authorize skipping ahead.

Each iteration executes at most one official PT task, runs focused verification plus the full suite, creates exactly one implementation commit on success, updates the roadmap and durable state in that commit, advances to the next eligible task, and exits. Ordinary success must not create `stop.md`.

All tasks inherit `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. Fixture-only work is autonomous. If a task genuinely requires public HTTP or fixture refresh, it records the exact requirement, remains TODO or becomes honestly BLOCKED, creates root `stop.md`, and exits.

The specifications deliberately reuse completed Epic 0 and Epic 2 work. Existing historical specifications and logs remain authoritative evidence for their completed scopes.
