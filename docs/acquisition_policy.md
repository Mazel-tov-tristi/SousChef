# Acquisition compliance and safety policy

This policy applies to every SousChef fixture, live check, adapter, and future scheduled acquisition process.

## Mandatory source and network rules

1. Acquire only from publicly accessible sources.
2. Respect applicable site terms and robots directives.
3. Use reasonable request rates.
4. Identify SousChef honestly when a user agent is introduced.
5. Do not bypass authentication.
6. Do not bypass CAPTCHAs.
7. Do not bypass anti-bot challenges.
8. Do not bypass age gates.
9. Do not simulate checkout.
10. Do not collect private account data.
11. Do not collect cookies or session tokens.
12. Do not invent missing data.
13. Preserve source attribution and retrieval evidence.
14. Store only data necessary for SousChef functionality.
15. Keep deterministic fixture tests separate from live checks.
16. Make live checks bounded and explicitly opt-in.
17. Stop and return `BLOCKED_BY_SOURCE` when access requires prohibited behavior.
18. Do not blindly retry permanent HTTP 4xx failures.
19. Do not treat product presence as inventory availability.
20. Do not treat an observed price as a guaranteed future price.

Fixtures must be manually reviewed, minimal, deterministic, free of credentials and personal data, and never automatically refreshed during tests. A failure never triggers fallback from fixture to live acquisition or from live acquisition to fabricated evidence.

## Recipe content

SousChef may retain recipe titles, source URLs, ingredient lines, yield, and basic metadata needed for functionality. It does not store full instructions unless they are explicitly licensed or demonstrably necessary and permitted. Recipe images are not downloaded by default; an image URL may be retained as source metadata when useful. Source content must not be republished as if SousChef authored it.

## Regulated products

Age-restricted metadata may be preserved. This layer never bypasses an age gate and provides no direct purchase or checkout flow for restricted products. When compliant public evidence is unavailable, the missing product or price remains explicit. No product or price fixture may be fabricated.

## Evidence and failures

Provenance records where and when evidence was obtained without claiming ownership, licensing, or permission. Raw source bodies belong in controlled snapshots rather than ordinary result payloads. Results and errors must not expose credentials, cookies, authorization headers, absolute local paths, raw HTML bodies, or stack traces. Permanent absence, unsupported structure, prohibited access, transient network failure, and HTTP failure remain distinct controlled outcomes.
