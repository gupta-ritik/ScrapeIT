# ScrapeIT

ScrapeIT compares online shopping offers by product variant. The default catalog uses two clearly labeled demo providers. The provider registry lists 176 retail candidates, with zero live retailers enabled in the default configuration.

## Run locally

With Docker Desktop or Docker Engine and Compose installed:

```sh
docker compose up --build
```

Open [ScrapeIT](http://localhost:3000). The API documentation is at [localhost:8000/docs](http://localhost:8000/docs). PostgreSQL stores accounts, watchlists, observations, and alerts. Redis caches completed searches. The worker records observations and checks live offers against saved targets.

For development without Docker, install Python 3.14 and Node.js 22 or newer. From the repository root:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd apps/web
npm ci
npm run dev
```

The local API uses SQLite by default. Run `.venv/Scripts/python -m backend.app.worker --once` from the repository root to populate the demo history, or omit `--once` to run continuously. On Unix, use `.venv/bin/python`.

Search for iPhone 15, headphones, or basmati rice to compare demo variants. A demo grocery offer exercises postal-code availability with `110001`, `400001`, or `560001`. Select USD and search for Sony headphones to try a separate currency with unknown tax. The basket estimates the sum of eligible listed unit totals. Bundle discounts and combined shipping require provider order-level data.

The legacy Flask UI remains available through `python main.py` at port 5000 and uses the same offline fixture catalog.

## Clients

- **Web** supports progressive search, product comparison, provider status, price history, a watchlist, in-app alerts, a calculator, basket estimates, and a LangGraph shopping assistant. The assistant uses catalog evidence and deterministic price selection. Web sessions are held in memory and require sign-in again after reloading.
- **Android** lives in [apps/mobile](apps/mobile). Run `npm ci` and `npm run android` there with an Android emulator and a compatible Expo development environment. The Android emulator defaults to `http://10.0.2.2:8000`. Set `EXPO_PUBLIC_API_URL` for another API origin and use HTTPS outside local development. Android includes search, watchlist, and alert inbox. Configure alert targets in the web UI.
- **Chromium extension** lives in [apps/extension](apps/extension). Enable Developer mode on the browser's extensions page and load that folder as an unpacked extension. The popup calls the local API on explicit searches. It has no content scripts, tab access, or background collection.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `SCRAPEIT_DEMO` | `true` | Include the demo catalog |
| `SCRAPEIT_DATABASE_URL` | `.scrapeit.sqlite3` | SQLite path or PostgreSQL URL |
| `SCRAPEIT_REDIS_URL` | Unset | Shared search cache. Uses bounded in-process cache when unset |
| `SCRAPEIT_FEED_CONFIG` | Unset | Path to the approved-feed manifest |
| `SCRAPEIT_WEB_ORIGINS` | Localhost and 127.0.0.1 on port 3000 | Comma-separated browser origins |
| `SCRAPEIT_PROVIDER_TIMEOUT` | `2` seconds | Provider deadline, including waiting for capacity |
| `SCRAPEIT_CACHE_SECONDS` | `45` seconds | Search cache TTL. Use an agreement-compatible value |
| `SCRAPEIT_WORKER_INTERVAL` | `300` seconds | Observation cycle interval |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Web API origin at build time. Compose builds with `/api` |
| `SCRAPEIT_API_PORT`, `SCRAPEIT_WEB_PORT` | `8000`, `3000` | Compose host ports |

## Enable an approved feed

Record the provider's written approval, allowed domains, API or feed contract, region, data limits, and refresh schedule. Keep the upstream importer and its credentials private. The implemented adapter imports a local JSON feed exported by an authorized operator. It makes no retailer network requests.

Set `SCRAPEIT_FEED_CONFIG` to a JSON manifest like the example below. Feed paths resolve relative to the manifest. Mount the manifest and feeds read-only in both backend and worker containers. Explicitly list each allowed product-link hostname.

```json
[
  {
    "provider": "croma",
    "approval_reference": "replace-with-your-signed-feed-approval",
    "domains": ["www.croma.com"],
    "path": "croma.json"
  }
]
```

Each record needs a source SKU, name, explicit variant, category, currency, and timezone-aware UTC observation timestamp. Optional fields include the shared product identity, item/shipping/tax amounts in minor units, eligible postal codes, availability, and allowlisted HTTPS purchase URL. See the [fixture format](backend/fixtures/market.json) and [schema](backend/app/providers.py). Use a shared product ID only for verified equivalents. Atomically replace feed files when publishing exports.

For Compose, save the manifest as `feeds.json` in the approved feed directory, set `SCRAPEIT_FEED_DIR` to that directory, and run `docker compose -f compose.yaml -f compose.feed.yaml up --build`. This override mounts the directory read-only on both services and defaults to live-only mode. New searches read the current files. The visible Compare page refreshes every 30 seconds after a feed loads, and the worker records snapshots on its configured interval. The source must publish updated exports for prices to change.

The demo catalog includes the black 256 GB and 512 GB iPhone 17 variants. Their demo listings omit price and availability. The comparison cards link to Apple India and Flipkart to check current price and stock.

## Verification

Run from the repository root:

```powershell
.venv/Scripts/python -m ruff check backend main.py
.venv/Scripts/python -m mypy backend/app
.venv/Scripts/python -m pytest -q
```

In `apps/web`, run `npm run lint`, `npm run typecheck`, and `npm run build`. With the local web and API running, run `npx playwright install chromium` and `npm test`. In `apps/mobile`, run `npm run typecheck` and `npm run build`. The latter exports the Android bundle.

Run `python -m backend.export_schema` and then `npm run generate:api` in `apps/web` after editing the API contract.

## Deployment and release boundaries

Compose is a local setup. Before public deployment, provision database credentials and backups, configure HTTPS, apply request limits at the gateway, and run database migration and restore checks against a copy of production data. Roll back application images as a unit. Restore a database backup if a future migration breaks compatibility. Application exceptions include an `X-Request-ID` for correlation. Worker outcomes are emitted to logs.

Historical analysis uses non-demo in-stock observations. The 30-day median needs five observation days. A one-day forecast is emitted only when the tested method outperforms a last-price baseline with at least ten consecutive-day evaluations. The assistant relies on the catalog and does not require a paid model.

The checkout occurs on retailer sites. Public deployment, retailer approval and integration verification, push delivery, a signed Android build, and Chrome Web Store publication require separate release work. The earlier README stated MIT, but the Git tree contains no license file. The owner should confirm the license before distribution.
