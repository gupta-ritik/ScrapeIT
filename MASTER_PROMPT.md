# ScrapeIT 2.0 — Codex master prompt

Act as a principal full-stack engineer, data engineer, applied ML engineer, security reviewer, and product designer. Upgrade the existing gupta-ritik/ScrapeIT repository in the current workspace into an extensible shopping intelligence platform for India first, with international expansion. Work on actual files, not just a proposal. Read AGENTS.md and all relevant documentation before edits.

## Inspect before changing
- Inspect git status, branch, tree, history, README, main.py, Templates, static assets and existing changes. Never overwrite unrelated user work or force-push. Verify every prior audit finding against current code.
- Establish a baseline: reproduce startup, document dependency and template-path failures, run available tests, inspect provider response handling. Do not claim live access without authorized verification.
- Write a concise implementation plan and update TASKS.md. Use small reviewable changes; preserve the legacy Flask app until the replacement passes smoke tests. No commits, pushes, paid services or production deployments without explicit permission.

## Product scope
Build responsive web, Android client and browser extension backed by one API. Support universal search, category-aware provider selection, filters, sorting, matched offers, purchase links, effective price breakdown, location-dependent availability, historical prices, watchlists, alerts, genuine discount analysis, grounded AI recommendations and shopping basket optimization. Prioritize Indian electronics and general retail; expand to fashion, groceries, beauty, furniture, books and other categories. International support must preserve currencies, taxes and shipping eligibility. Service comparisons are separate future modules, not mixed with physical products.

## Mandatory phases
1. Stabilize legacy app: lowercase templates or configure template_folder, remove shared global lists, use typed records, correct price parsing, URL encoding, browser cleanup and timeouts, disable production debug, fix localhost and incorrect GitHub links; add dependency lock, tests, license verification and CI.
2. Establish modular monorepo: Next.js/TypeScript web, FastAPI Python backend, PostgreSQL, Redis and bounded background workers; Docker Compose local environment. Use migrations, generated OpenAPI types and env validation. Avoid unnecessary microservices.
3. Implement provider registry and adapter contract. Register the full catalogue in PLATFORMS.md as candidates. Verify terms, access, geography, API/feed availability and limits before enabling any provider. Implement at least one authorized integration when credentials are available; otherwise use explicitly marked offline fixtures and disabled adapters. No CAPTCHA bypass, anti-bot evasion, private endpoints or unauthorized collection. Never invent data or label mocks as live.
4. Build normalized search pipeline: validate query, infer category, select eligible providers, fan out with bounded concurrency and deadlines, normalize, deduplicate, match exact variants, return progressive partial results and provider statuses. Persist provenance and timestamps. Use Decimal or integer minor units, not floats for money.
5. Build web UX: search, results, product detail, side-by-side comparison, history, saved products, alerts, AI assistant, settings, provider status. Include loading, empty, offline, error and stale states. Use accessibility, responsive layouts and real links; no placeholder buttons.
6. Add authenticated price observation and alert workers, effective price rules, transparent historical analysis; forecasting only with sufficient data and backtesting. Add grounded LangGraph assistant with read-only tools, evidence IDs and explicit uncertainty. No LLM for deterministic arithmetic or exact-match overrides.
7. Add Expo Android client and Manifest V3 extension after web/API contracts stabilize. Use shared types, minimal extension permissions, secure token storage, user-controlled notifications. No collection of unrelated browsing or personal data.
8. Harden and verify: unit, integration, contract, UI and concurrency tests; security review, accessibility checks, load tests with fixtures; CI, deployment docs, observability and rollback. Report exact commands, results, remaining blockers, costs and enabled provider counts.

## Delivery rules
- Complete the highest-priority feasible vertical slice before expanding. Do not claim all 150+ providers are working. Track each provider as candidate, approved, implemented, verified, degraded or disabled.
- Use free/local development defaults; never promise free production hosting or paid retailer access. Ask before adding billable dependencies or provisioning resources.
- Every feature must have acceptance criteria, error handling and tests. Keep docs in sync. Never silently delete features or hide failures.
- At the end of each work session report changed files, tests run, actual results, migrations, environment variables, known limitations and next tasks. If blocked by credentials, implement the safe interface and fixture tests and identify the exact missing access.

Begin by inspecting the repository and implementing Phase 1, then proceed in priority order as far as verification allows. Do not stop at scaffolding if a working vertical slice is feasible.
