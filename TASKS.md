# Implementation checklist

## Implementation order

Stabilize the legacy entry point, build the API and local data services, connect the web comparison flow, then add saved products, pricing, and client apps. Validate with fixture-based tests and a local Compose run before enabling retailer access.

## Verified on 2026-12-01

- [x] Inspect Git, repository history, source, and project specs. The original entry point failed with missing Flask, requested the wrong template directory on case-sensitive filesystems, and used global search state.
- [x] Stabilize the Flask entry point. `main.py` uses request-local typed records and the explicit template directory. The legacy test exercises initial rendering, validation, and request isolation. Offline fixture reads replace the old browser and network calls.
- [x] Add pinned dependencies, CI, and offline tests. Local `pytest` passed nine tests. The CI workflow is in the workspace. Git contains no standalone license file.
- [x] Build the Next.js app, FastAPI API, SQL migration, Redis cache, and worker. The web production build passed. Compose smoke checks verified two matched variants, two PostgreSQL observations for the first variant, and a Redis cache entry.
- [x] Implement the provider registry, labeled fixtures, and approved-feed adapter. The offline contract test checks links, provenance, and schema validation. The default lists 176 disabled retail candidates and two demo feeds.
- [x] Implement bounded search fan-out, progressive results, exact variant grouping, sorting, and cache. Tests cover partial results, timeouts, postal codes, missing totals, currency, and 40 concurrent searches.
- [x] Build the search, comparison, and account flows. Nine Playwright tests passed against Compose, covering search, product details, basket totals, signup, watchlist, alert controls, account deletion, keyboard focus, five viewport sizes, and the popup UI.
- [x] Implement observations, saved products, and in-app alerts. Tests cover ownership, deletion, demo and live provenance, and alert deduplication with an approved-feed fixture.
- [x] Implement coupon and cashback calculation, basket estimates, historical analysis, and forecasting gates. Tests cover known and unknown totals, minimums, and forecast backtesting.
- [x] Implement the read-only LangGraph assistant. Evaluations verify budget limits, evidence, demo labeling, and empty inventory.
- [x] Build the Android MVP and Chromium extension sources. Expo Android bundle export and TypeScript checks passed. Chromium loaded the unpacked extension in an isolated profile and returned two variants from the local API.
- [x] Document configuration, migration, local deployment, and rollback in the README.

## Release work

- [ ] Verify retailer access and enable a production feed. Provider credentials, data contracts, and approval evidence have yet to be supplied.
- [ ] Test a signed Android build on a device and publish through the relevant stores after approval.
- [ ] Complete production security, accessibility, and load testing. Local evidence covers account isolation, purchase-link allowlisting, async load with fixtures, responsive layouts, and keyboard focus. The frontend design checker still flags layout rules for a content-driven app.
- [ ] Configure production alerts and operations. In-app alerts work. Push delivery, production infrastructure, and a restore/rollback exercise remain release work.
