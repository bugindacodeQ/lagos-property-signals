# Project roadmap

## Product goal

Build a Lagos real-estate data product that supplies traceable property records, historical changes, market signals, and delivery formats suitable for customer analytics and model training.

**Initial scope:** one Lagos property segment and a small set of sources. Expand geographic and property-type coverage after the first end-to-end feed is reliable.

## 1. Define the customer product

- Identify first customer type: real-estate platforms, developers, lenders, investors, analytics teams, or model builders.
- Define the first paid/useful outputs: current listings, listing history, market aggregates, opportunity signals, or training snapshots.
- Set geographic boundary, property types, refresh target, latency target, and coverage target.
- Document which fields customers can receive and what rights we have to deliver them.

**Deliverable:** a one-page data product specification and acceptance criteria.

## 2. Register and secure sources

- Create a source register with owner, URL/feed, access method, permitted use, attribution, rate limits, cost, coverage, and contact.
- Choose the first listing-level source and one independent source for validation or enrichment.
- Identify transaction/land-record sources separately; do not treat asking prices as sale prices.
- Decide which sources supply agent or owner contact data, and define separate handling for personal data.

**Deliverable:** source inventory and a first source adapter target.

## 3. Build source adapters and raw capture

- Add HTTP/HTML, API, file-feed, and Selenium adapters where each source requires them.
- Implement discovery, pagination, detail fetches, retries, backoff, timeouts, checkpoints, and source-specific throttling.
- Capture response bytes, URL, fetch time, HTTP status, content type, source identifier, and run identifier.
- Store immutable raw objects in S3; keep a queryable capture manifest in the database.
- Detect changed content and avoid duplicate object storage.

**Deliverable:** repeatable live collection for the first source, with run statistics and raw replay capability.

## 4. Extract and normalize records

- Define separate schemas for listings, properties, sale transactions, agencies/agents, and market aggregates.
- Parse price, currency, rent period, dates, location, beds, baths, floor/land area, property type, status, and source IDs.
- Keep the raw value alongside normalized values where parsing is uncertain.
- Version parsers so historical captures can be reprocessed after fixes.
- Quarantine records that fail schema or quality checks rather than silently dropping them.

**Deliverable:** documented canonical tables populated from real captures.

## 5. Resolve identity and location

- Match repeated listing observations using stable source IDs.
- Detect relisted or cross-posted properties with conservative matching rules and confidence scores.
- Normalize Lagos place names and administrative areas.
- Geocode addresses or assign area centroids only when the data supports that precision; store precision and provenance.
- Join properties to neighborhoods and other permitted geospatial layers.

**Deliverable:** stable listing/property IDs and a map-ready location table with confidence flags.

## 6. Preserve history and build signals

- Maintain append-only listing observations and current-state views.
- Derive first/last seen, price changes, status changes, estimated days on market, and relisting events.
- Build comparable-property groups and neighborhood aggregates with minimum sample thresholds.
- Distinguish observed facts from estimates and mark stale or low-confidence signals.

**Deliverable:** reproducible property and neighborhood feature tables.

## 7. Production storage and serving

- Use S3 for immutable raw files and versioned Parquet releases.
- Use PostgreSQL/PostGIS for canonical entities, spatial queries, and serving metadata.
- Define partitioning, indexes, retention, backup, and restore procedures.
- Publish an API and bulk exports with schema version, release date, and as-of timestamp.
- Add event streaming only for customers who need low-latency updates; publish change events from committed records rather than raw scrape attempts.

**Deliverable:** documented API/bulk dataset contract and a customer-consumable release.

## 8. Score and model

- Start with explainable rules and comparable asking-price analysis.
- If verified sale outcomes become available, train a valuation baseline with time-based validation.
- Report error by geography, property type, price band, and data quality level.
- Version features, model, training data, and evaluation results.
- Expose score reasons and confidence; avoid presenting asking-price comparisons as sale valuations.

**Deliverable:** benchmarked opportunity score and, if supported by outcome data, a valuation model.

## 9. Build the dashboard

- Create an interactive Lagos map with filters for type, area, price, recency, and score.
- Show property detail, source links, observation history, price changes, and data-quality flags.
- Add neighborhood trend views and export/download controls appropriate to customer rights.
- Add authentication and customer-specific access when publishing externally.

**Deliverable:** useful customer-facing map and analytics view.

## 10. Operate and maintain it

- Schedule collectors and transformations; make jobs idempotent and restartable.
- Monitor collection success, parse failure, source drift, missingness, duplicate rate, freshness, and delivery lag.
- Alert on broken adapters and unexpected data shifts.
- Add meaningful automated tests, CI, deployment configuration, secrets management, and cost monitoring.
- Document incident response, data correction, and source removal procedures.

**Deliverable:** an operated pipeline with measurable service and data-quality targets.

## Current state

- Python package and CLI scaffold exist.
- A live `capture-url` command stores immutable raw bytes and metadata locally, with optional S3 object upload.
- One real published market-report PDF has been captured to verify this path.
- A configured `npc_market` adapter uses a persistent discovery queue, exact Lagos segment paths, and a robots policy check. Thirteen relevant Lagos market pages have been captured, plus one locality subpage captured before exact path scope was added.
- The parser extracted 41 overall Lagos locality observations and 366 additional observations across flat and house segments. It also extracted three comparable monthly figures per relevant page. A repeat extraction inserts no duplicates.
- A partner CSV intake and source-rights gate now exist for real listing data. Import and export require a current recorded redistribution grant; training export also requires training rights.
- Versioned market-data releases include real locality, monthly, and segment CSVs, optional Parquet, a manifest, attribution, file hashes, and quality counts. The current local release has 407 locality-by-segment rows and 39 segment-month rows. A listing release builder produces current, change, and point-in-time signal files from an approved partner feed. Comparable asking-price medians require five peers. Fetched source pages are requeued when their refresh interval is due.
- A local read-only API with per-customer keys, source entitlements, and per-request listing rights checks, plus a local operator dashboard, are implemented. An API smoke test against a copy of the real warehouse returns 41 overall areas, 3 overall monthly rows, and 407 segment rows. Neither is deployed or customer validated.
- No signed listing-level partner agreement or feed is present, so no listing-level source is yet cleared. No Postgres schema, deployed API, stream, verified sale-price model, or production dashboard exists. A real market release with Parquet has been produced locally. The Windows Task Scheduler job `PropertySignals-MarketDaily` is registered for 08:00 Africa/Lagos; it runs only when this machine and its network are available.

## Next concrete milestone

Choose the first listing-level source and its target property segment. Build one adapter that discovers and captures real listing pages, extracts a canonical listing record, and reports coverage and parse failures. Then connect that adapter to S3 and PostgreSQL.
