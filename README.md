# Real Estate Property Signal Pipeline

A Python data pipeline for collecting Lagos real-estate source material, retaining historical observations, producing property and market signals, and delivering datasets for analytics and model training.

See the [full project roadmap](docs/roadmap.md) for the build sequence and deliverables.
Release 1 is defined in the [product specification](docs/product-spec.md): Lagos residential sale listing intelligence for agents and brokerages.
The [partner-feed intake](docs/partner-feed.md) defines the listing-level data contract and rights gate. No partner feed has been provided yet.
The [brokerage pilot](docs/buyer-pilot.md) defines the first offer, buyer interview, and acceptance gates.
The [partner outreach template](docs/partner-outreach.md) supports source acquisition. Supplier rights and listing inventory are still pending.

## Target architecture

```text
Source adapters (HTTP / BeautifulSoup / Selenium / licensed feeds)
    -> immutable raw captures (local development; S3 in production)
    -> extraction and normalization
    -> PostgreSQL + PostGIS (current entities and geospatial queries)
    -> Parquet on S3 (versioned analytics and training datasets)
    -> API / event stream / dashboard
```

The first runnable component is **raw capture**. It fetches a real URL, stores the response bytes under a SHA-256 name, and records the URL, fetch time, HTTP metadata, and object location in SQLite. The same URL can be captured again; identical bytes do not create another object. This is a source-neutral foundation for later adapters.

## Run a real capture

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[parquet]"
property-signals capture-url "https://example.com/a-permitted-property-data-page"
```

To mirror the raw object to S3, install the S3 extra and set a bucket:

```powershell
python -m pip install -e ".[s3]"
property-signals capture-url "https://example.com/a-permitted-property-data-page" --s3-bucket YOUR_BUCKET
```

AWS credentials use the normal boto3 credential chain. Raw bytes go under `raw/sha256/<digest>`; the local SQLite capture manifest is at `data/warehouse/properties.sqlite3`. The S3 bucket is an optional destination, not a required local dependency.

## Run source discovery and extraction

The checked-in `npc_market` source config covers **licensed published market statistics**, not individual listing records. It demonstrates the source registry, persistent discovery queue, scoped crawling with a robots check, immutable capture, and replayable extraction.

```powershell
property-signals crawl-source sources/npc_market.json --max-pages 1
property-signals extract-market --all-captures
```

`crawl-source` discovers more in-scope pages and leaves them pending for a later run. Use `--retry-failed` to requeue failed URLs. `extract-market --all-captures` parses the latest captured Lagos page for each segment into locality and monthly observations and reports source-suppressed areas. Running extraction again does not duplicate rows for the same captured content.

To package the real licensed market data as versioned locality and monthly CSVs with source attribution and quality metadata:

```powershell
property-signals publish-market
```

The output is under `data/releases/lagos_market_areas/npc_market/`. It includes overall locality and monthly tables, locality tables by property type, and citywide monthly series by property type and bedroom count. NPC currently repeats its unfiltered locality table on bedroom-filtered pages, so bedroom-level locality prices are excluded. Repeating the command with unchanged inputs returns the same release ID. Add `--s3-bucket YOUR_BUCKET` to upload the release files and manifest to S3.
Install `.[parquet]` and add `--parquet` to include typed Parquet files in the same content-addressed release.

For market-data monitoring, `sources/npc_market.json` makes captured URLs due again after one hour. The local `PropertySignals-MarketHourly` task runs `scripts/refresh-market.ps1`; the old daily task is disabled. Its current Windows logon mode is interactive, so it queues when the account has no interactive session. Use an always-on collector host with a service account for unattended operation. The script stops if a crawl fails or if the Lagos capture is older than 24 hours. The storefront displays the latest source check time. A source update is detected at the next successful poll, not at the instant it occurs. The GitHub-hosted crawler has encountered source HTTP 403 responses, so it is not a reliable replacement for the local collector.
Run `property-signals health-check` to inspect freshness and row counts. Add `--require-listings` when the listing feed is live; it currently fails because no listing grant or feed exists.

After a signed partner grant and actual listing feed are available, `property-signals publish-listings PARTNER_ID` creates a separate current-listing, change-feed, and point-in-time signal release. It cannot publish an unapproved source. Comparable medians require at least five other active listings in the same area, property type, and bedroom group. `days_observed` measures observed feed history, not verified days on market. Each daily sighting keeps the hash of the exact row it saw, so a price moving from A to B and back to A remains two changes.

## Serve permitted data

The read-only API uses a separate key and source entitlement for each customer. It checks current listing redistribution rights on every request:

```powershell
python -m pip install -e ".[api]"
property-signals create-client pilot_brokerage
property-signals grant-client-source pilot_brokerage npc_market
python -m uvicorn property_signals.api:app --host 127.0.0.1 --port 8000
```

Store the issued key securely; it is printed only once. Grant a listing source to a customer only after its source rights are recorded. Send `X-API-Key` with requests to `/v1/market/areas`, `/v1/market/monthly`, `/v1/market/segments`, `/v1/sources/{source_id}/listings`, `/v1/sources/{source_id}/signals`, or `/v1/sources/{source_id}/changes?since=2026-12-30T00:00:00%2B00:00`. The change feed returns new listings, price changes, and status changes in observation order; `since` is an exclusive timestamp. It is a polling feed, so clients should use the overlap and deduplicate events when paginating across a live update. The API is local by default; use a managed gateway, TLS, usage logs, and rate limits before exposing it publicly. Set `PROPERTY_SIGNALS_DB` to point at another SQLite warehouse. The local operator [dashboard](dashboard/README.md) shows market areas, a monthly trend, market segments, and permitted listing signals.

The source config is the boundary for one adapter. Additional discovery and ingestion methods can be added without changing the raw-object or provenance model.

## Lagos administrative boundaries

`geoBoundaries` is a second live, openly licensed source for state and LGA polygons. Its Nigeria release identifies 20 Lagos LGAs. The adapter verifies pinned SHA-256 digests before retaining raw GeoJSON and loading the Lagos subset into the warehouse. A changed upstream file fails closed for review.

```powershell
property-signals refresh-boundaries
property-signals grant-client-source pilot_brokerage geoboundaries_nga
```

Customers with that source entitlement can fetch `/v1/geo/lagos-state` and `/v1/geo/lagos-lgas`. Responses carry the source, checksum, and CC BY 4.0 attribution. This source supplies geometry, not listings, sold prices, or property ownership records. The release comes from [geoBoundaries](https://www.geoboundaries.org/) with GRID3 attribution; see its [Nigeria ADM1](https://www.geoboundaries.org/api/current/gbOpen/NGA/ADM1/) and [ADM2](https://www.geoboundaries.org/api/current/gbOpen/NGA/ADM2/) metadata.

## Browse the market data portal

The [market data portal](dashboard/README.md) offers a designed interface for
selecting Lagos locality data, previewing real asking-price statistics, and
downloading filtered CSV or full Parquet releases. It is a local market-data
experience, also published at https://bugindacodeq.github.io/lagos-property-signals/.
Listing delivery remains behind source rights and customer access. The scheduled
GitHub Actions workflow deploys a verified market release and archives each
version in `public/releases/`. NPC currently returns HTTP 403 to the GitHub
runner, so `scripts/refresh-market.ps1` is the local collection path; see
`dashboard/README.md` for its machine and scheduling requirements.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/property_signals/ingest/` | Live source capture and future source-specific adapters |
| `sources/` | Per-source scope and provenance configuration |
| `src/property_signals/clean/` | Extraction, normalization, deduplication, geocoding |
| `src/property_signals/features/` | Historical and neighborhood signals |
| `src/property_signals/scoring/` | Valuation or opportunity scoring |
| `src/property_signals/storage.py` | Raw capture manifest and local warehouse |
| `data/raw/` | Local immutable source objects, ignored by Git |
| `data/processed/` | Local transformation output, ignored by Git |
| `data/warehouse/` | Local metadata and query stores, ignored by Git |
| `dashboard/` | Consumer-facing map dashboard |
| `docs/` | Source register, architecture, schemas, and operations notes |

## Build sequence

1. Register a source and implement its adapter. Record source terms, endpoint or access method, identifiers, pagination, refresh cadence, and expected fields.
2. Capture raw pages or API responses and audit fetch success, freshness, and content changes.
3. Parse listing, property, transaction, and market records into distinct schemas. Keep asking prices separate from confirmed sold prices.
4. Resolve duplicate listings and property identities across sources; retain every historical observation and its provenance.
5. Add geocoding, spatial joins, and signal features. Publish versioned Parquet datasets and a query API.
6. Add a consumer dashboard and, when data warrants it, a benchmarked valuation or opportunity model.

## Data product standard

Every published record should carry its source, source record ID, capture time, extraction version, and quality flags. Dataset releases should report coverage, missingness, duplicate rate, freshness, and schema version. Training exports need an `as_of` time so models cannot accidentally see later information.
