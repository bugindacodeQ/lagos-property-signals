# Partner listing feed intake

This is the direct path to a listing-level B2B dataset: an agency, MLS, developer, or feed provider supplies records and grants the rights needed for the intended customer delivery. A scraped dataset with an unclear upstream licence is not automatically cleared by a downstream uploader's licence label.

## Feed contract

CSV encoded as UTF-8. Each row represents the partner's observation of one residential sale listing.

| Column | Required | Meaning |
| --- | --- | --- |
| `source_record_id` | Yes | Stable listing ID in partner system |
| `status` | Yes | One of `active`, `under_offer`, `sold`, `withdrawn`, `expired`; `sold` is partner-reported status, not a verified transaction price |
| `asking_price_ngn` | Yes | Whole-property asking price in NGN, positive integer |
| `area` | Yes | Lagos locality supplied by partner |
| `property_type` | Yes | Partner property type |
| `address_raw` | No | Address as supplied; may be blank |
| `beds` | No | Bedroom count |
| `baths` | No | Bathroom count |
| `listing_url` | No | Partner's listing URL or record link |
| `listed_at` | No | Date or timestamp the partner first listed the property |
| `latitude`, `longitude` | No | Coordinates supplied by partner; precision must be documented separately |
| `floor_area_sqm` | No | Floor area in square metres |

The importer validates all rows before recording the original CSV as an immutable raw capture, then stores each distinct row as a listing observation. Reimporting identical rows adds no observations. It does not claim a listing has sold merely because it disappears from a later feed. The feed must contain at least one row and unique source record IDs.

## Rights evidence record

Before importing or exporting, an operator reviews the partner's signed agreement and records a small JSON grant file. The JSON is an internal control record, not a substitute for the signed agreement. Store the agreement in a controlled location and use its document ID or secure location as `evidence_ref`.

Required JSON fields:

```json
{
  "source_id": "partner_source_id",
  "evidence_ref": "signed-agreement-document-id",
  "evidence_path": "path-to-signed-agreement.pdf",
  "reviewed_by": "name-of-person-who-checked-the-agreement",
  "redistribution_allowed": true,
  "model_training_allowed": false,
  "valid_from": "YYYY-MM-DD",
  "valid_until": null
}
```

Set the permission booleans to the actual agreement terms. An expired or absent grant blocks import and export. Training export also requires `model_training_allowed`.
The command checks that the evidence file exists and stores its SHA-256 hash; it does not interpret the agreement. The named reviewer is responsible for the permission values.

## Commands

```powershell
property-signals record-rights path\to\reviewed-grant.json
property-signals import-partner-csv partner_source_id path\to\real-feed.csv
property-signals pull-partner-csv path\to\private-feed-config.json
property-signals publish-listings partner_source_id
property-signals publish-listings partner_source_id --for-training
```

The last command succeeds only when training rights are recorded. Keep rights documents and partner feed files out of Git.

For an approved recurring HTTPS feed, keep its config in `private/`:

```json
{
  "source_id": "partner_source_id",
  "feed_url": "https://partner.example/exports/lagos-sale.csv",
  "authorization_env": "PARTNER_FEED_AUTHORIZATION"
}
```

Set `PARTNER_FEED_AUTHORIZATION` to the complete HTTP Authorization value in the process environment. The collector checks source rights **before** fetching, restricts redirects to the same HTTPS host, rejects credentials in URLs, caps responses at 20 MiB, and stores the original bytes and capture metadata. Add `--s3-bucket YOUR_BUCKET` to mirror raw captures; use the same option with `publish-listings` for versioned customer exports. Schedule this command only after a real source grant and feed credentials are in place.

`scripts/run_listing_daily.ps1 -ConfigPath private/feed.json -S3Bucket YOUR_BUCKET` runs collection, Parquet release creation, and a listing-specific health check in sequence. The health check requires at least 20 distinct listing IDs from one cleared source, observations on two separate days, and a latest sighting no older than 48 hours. These are minimum operational checks; buyer acceptance, coverage, and contract obligations must still be reviewed separately.

## Source procurement questions

- Does the partner control or have authority to license every supplied listing and field?
- Can we store historical snapshots, create derived analytics, redistribute records to paying customers, and offer model-training exports?
- Are images, descriptions, agent contacts, and precise addresses included in those rights, or excluded?
- What attribution, deletion, correction, expiry, refresh, and audit obligations apply?
- How will the partner deliver updates and stable IDs?

The first signed partner feed closes the current listing-source gap. Until then, the pipeline can accept a feed but does not claim any third-party listing source is cleared.

## Update latency

If a supplier can send a complete CSV snapshot whenever it changes, run the separate intake app with `uvicorn property_signals.ingest_webhook:app --host 0.0.0.0 --port 8010` behind TLS and a gateway with request limits. Set `PROPERTY_SIGNALS_WEBHOOK_SECRET_<SOURCE_ID>` (uppercase source ID) to a unique secret for that supplier, `PROPERTY_SIGNALS_DB` to the persistent warehouse path, and optionally `PROPERTY_SIGNALS_S3_BUCKET`. The supplier sends `POST /v1/ingest/<source_id>/listing-snapshot` with `Content-Type: text/csv`, `X-Feed-Timestamp: <current ISO-8601 timestamp with timezone>`, and `X-Feed-Signature: sha256=<hex HMAC-SHA256 over timestamp bytes, one newline byte, then the exact CSV bytes>`. The timestamp must be within five minutes of the server clock. The endpoint verifies the signature, enforces the source grant, saves the raw capture, imports observations, and publishes a release. The customer API reads the same persistent warehouse and sees new records after the request succeeds. Keep the intake service separate from the customer API and restrict its network access.

For suppliers without push support, schedule `scripts/run_listing_poll.ps1 -ConfigPath private/feed.json` every five minutes on an always-on host. Polling can only detect a change on the next successful check; it cannot guarantee collection at the exact moment the supplier updates. The feed agreement should specify the supplier's publish cadence and allowed request rate. The daily script remains useful for the product-readiness gate.
