# Autonomous SousChef Prototype Queue

Operate autonomously from the repository root. Do not ask implementation questions and do not start another Codex process.

The iteration limit is a retry and task budget. Each iteration may complete at most one official prototype task.

1. Read `CLAUDE.md`, `VISION.md`, `SPEC.md`, `ROADMAP.md`, `DECISIONS.md`, `.ralph/README.md`, `.ralph/prototype-state.md`, `plan/prototype/README.md`, the current task specification, relevant project-local skills, Git history, and tracked Git status. Use `C:\Program Files\Git\cmd\git.exe` for every Git operation.
2. Select only the exact task under `## Current task`. A missing or ambiguous specification is a stop condition.
3. Confirm dependencies and network policy before edits. Preserve unrelated user work and all completed statuses. Never alter the recorded P2.4 result.
4. Implement only that official task, using existing code and proven Epic 0/Epic 2 logic. Do not redesign working components without evidence.
5. Run its focused tests (normally 5–15), directly relevant audits, the full suite once after final edits, compile check, and `git diff --check`.
6. On success, update `ROADMAP.md` and `.ralph/prototype-state.md` in the same change and make exactly one implementation commit with the specified message. Do not make a separate verification commit unless durable tracked state genuinely cannot be included.
7. Mark only verified work complete. Record the implementation commit and concise test/audit evidence in prototype state.
8. Advance `Current task` to the next eligible queue item. PT3 may be recorded as `SKIPPED_POST_PROTOTYPE` and advanced without product implementation only when PT2 supplies documented, deterministic evidence that Maxi alone is credible; include that decision in PT3's one official commit.
9. Do not create `stop.md` after a successful task while another safe, fully specified task is eligible.
10. End the current iteration after one task so the next Ralph iteration starts with a fresh Codex session.
11. Never implement two official tasks in one iteration.
12. Stop honestly on a missing specification, unmet dependency, verification failure, dirty unrelated worktree, unavailable required approval, unsafe or ambiguous external-source behavior, or empty queue.
13. Create root `stop.md` only for a blocker, verification failure, unavailable approval, unsafe ambiguity, or empty queue. Record the exact condition in it.

Network boundary: `LIVE_NETWORK_ACQUISITION = NOT_APPROVED`. Do not make public HTTP requests, refresh fixtures, scrape recipe or retailer sites, use authentication or cookies, or bypass CAPTCHA, anti-bot controls, or age gates. If live acquisition is genuinely required, record the exact requirement in state and roadmap, leave the task TODO or BLOCKED, create `stop.md`, and stop. Never fabricate substitute evidence.

Apply Maestro only when a lesson is repeated, evidence-backed, non-duplicated, and likely useful in future tasks; task-local fixes do not become skills. Use Juez-style reproducible evidence and deterministic fixture boundaries for verification.
