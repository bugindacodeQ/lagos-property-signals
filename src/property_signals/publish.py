"""Versioned customer datasets with provenance and quality reports."""

import csv
import hashlib
import io
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from property_signals.ingest.partner_feed import require_rights
from property_signals.features.listings import is_stale, listing_signals
from property_signals.scoring.opportunity import score_listing
from property_signals.features.history import listing_history
from property_signals.clean.npc_market import supported_lagos_sale_url


def _csv_bytes(columns: list[str], rows: list[dict]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _parquet_bytes(columns: list[str], rows: list[dict]) -> bytes:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise RuntimeError("Install the Parquet extra: pip install -e '.[parquet]'") from exc
    integers = {"median_asking_ngn", "typical_low_ngn", "typical_high_ngn",
                "listing_count", "asking_price_ngn", "beds", "days_observed",
                "price_change_count", "comparable_count", "comparable_median_asking_ngn",
                "current_listings", "bathrooms", "bedrooms", "opportunity_score"}
    floats = {"month_change_pct", "baths", "latitude", "longitude", "floor_area_sqm",
              "price_change_pct", "below_comparable_median_pct"}
    booleans = {"reconstructed", "is_stale"}
    schema = pa.schema([
        pa.field(name, pa.int64() if name in integers else
                 pa.float64() if name in floats else
                 pa.bool_() if name in booleans else pa.string()) for name in columns
    ])
    table = pa.Table.from_pylist(
        [{name: (bool(row[name]) if name in booleans and row.get(name) is not None
                 else row.get(name) if row.get(name) is None or name in integers | floats
                 else str(row[name])) for name in columns} for row in rows],
        schema=schema,
    )
    output = pa.BufferOutputStream()
    pq.write_table(table, output, compression="zstd")
    return output.getvalue().to_pybytes()


def _release(
    *, output_root: Path, product: str, source_id: str,
    datasets: dict[str, tuple[list[str], list[dict]]], metadata: dict,
    s3_bucket: str | None = None, parquet: bool = False,
) -> Path:
    payloads = {filename: _csv_bytes(columns, rows)
                for filename, (columns, rows) in datasets.items()}
    row_counts = {filename: len(rows) for filename, (_, rows) in datasets.items()}
    if parquet:
        for filename, (columns, rows) in datasets.items():
            parquet_name = filename.removesuffix(".csv") + ".parquet"
            payloads[parquet_name] = _parquet_bytes(columns, rows)
            row_counts[parquet_name] = len(rows)
    files = {filename: {"rows": row_counts[filename],
                        "sha256": hashlib.sha256(payload).hexdigest()}
             for filename, payload in payloads.items()}
    fingerprint = json.dumps(
        {"product": product, "source_id": source_id, "files": files, "metadata": metadata},
        sort_keys=True, default=str,
    ).encode("utf-8")
    release_id = hashlib.sha256(fingerprint).hexdigest()[:20]
    release_dir = output_root / product / source_id / release_id
    if not release_dir.exists():
        release_dir.mkdir(parents=True)
        for filename, payload in payloads.items():
            (release_dir / filename).write_bytes(payload)
        manifest = {
            "schema_version": "1.0",
            "product": product,
            "source_id": source_id,
            "release_id": release_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": files,
            **metadata,
        }
        manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
        (release_dir / "manifest.json").write_bytes(manifest_bytes)
    else:
        manifest_bytes = (release_dir / "manifest.json").read_bytes()
        for filename, info in files.items():
            actual = hashlib.sha256((release_dir / filename).read_bytes()).hexdigest()
            if actual != info["sha256"]:
                raise ValueError(f"Existing release file changed: {filename}")
    if s3_bucket:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("Install the S3 extra: pip install -e '.[s3]'") from exc
        client = boto3.client("s3")
        prefix = f"releases/{product}/{source_id}/{release_id}"
        for filename in files:
            client.put_object(
                Bucket=s3_bucket, Key=f"{prefix}/{filename}",
                Body=(release_dir / filename).read_bytes(),
                ContentType="application/vnd.apache.parquet" if filename.endswith(".parquet") else "text/csv",
            )
        client.put_object(
            Bucket=s3_bucket, Key=f"{prefix}/manifest.json",
            Body=manifest_bytes, ContentType="application/json",
        )
    return release_dir


def publish_market(
    connection: sqlite3.Connection, output_root: Path, *, s3_bucket: str | None = None,
    parquet: bool = False,
) -> Path:
    head = connection.execute(
        """SELECT content_sha256, release_month, source_url
           FROM market_area_observations WHERE source_id = 'npc_market'
             AND source_url = 'https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos'
           ORDER BY parsed_at DESC LIMIT 1"""
    ).fetchone()
    if head is None:
        raise ValueError("No extracted market observations available")
    digest, month, source_url = head
    base_capture = connection.execute(
        """SELECT fetched_at FROM captures WHERE source_id = 'npc_market'
           AND source_url = ? AND content_sha256 = ? ORDER BY id DESC LIMIT 1""",
        (source_url, digest),
    ).fetchone()
    cursor = connection.execute(
        """SELECT area, median_asking_ngn, typical_low_ngn, typical_high_ngn,
                  listing_count, month_change_pct
           FROM market_area_observations
           WHERE source_id = 'npc_market' AND content_sha256 = ? ORDER BY area""",
        (digest,),
    )
    columns = [item[0] for item in cursor.description]
    rows = [dict(zip(columns, row)) for row in cursor]
    monthly_cursor = connection.execute(
        """SELECT release_month, median_asking_ngn, typical_low_ngn,
                  typical_high_ngn, listing_count, month_change_pct,
                  released_at, reconstructed
           FROM market_month_observations WHERE source_id = 'npc_market'
             AND content_sha256 = ? ORDER BY release_month""",
        (digest,),
    )
    monthly_columns = [item[0] for item in monthly_cursor.description]
    monthly_rows = [dict(zip(monthly_columns, row)) for row in monthly_cursor]
    segment_columns = ["source_url", "source_capture_sha256", "captured_at",
                       "segment", "bedrooms", "release_month",
                       "area", "median_asking_ngn", "typical_low_ngn",
                       "typical_high_ngn", "listing_count", "month_change_pct"]
    segment_month_columns = ["source_url", "source_capture_sha256", "captured_at",
                             "segment", "bedrooms", *monthly_columns]
    segment_rows = []
    segment_month_rows = []
    latest_captures = connection.execute(
        """SELECT c.source_url, c.content_sha256, c.fetched_at FROM captures c JOIN (
             SELECT source_url, MAX(id) AS id FROM captures
             WHERE source_id = 'npc_market' GROUP BY source_url
           ) latest ON c.id = latest.id ORDER BY c.source_url"""
    ).fetchall()
    for segment_url, segment_digest, captured_at in latest_captures:
        parsed_url = urlsplit(segment_url)
        if not supported_lagos_sale_url(segment_url):
            continue
        if "/flats-apartments/" in parsed_url.path:
            segment = "flats_apartments"
        elif "/houses/" in parsed_url.path:
            segment = "houses"
        else:
            segment = "all_residential"
        bedroom_text = parse_qs(parsed_url.query).get("bedrooms", [None])[0]
        bedrooms = int(bedroom_text) if bedroom_text and bedroom_text.isdigit() else None
        # NPC's bedroom pages vary the citywide monthly series, but currently
        # repeat the unfiltered locality table. Publishing those rows as
        # bedroom-level area prices would create false segment observations.
        if bedrooms is None:
            for row in connection.execute(
                """SELECT release_month, area, median_asking_ngn, typical_low_ngn,
                          typical_high_ngn, listing_count, month_change_pct
                   FROM market_area_observations WHERE source_id = 'npc_market'
                     AND source_url = ? AND content_sha256 = ? ORDER BY area""",
                (segment_url, segment_digest),
            ):
                segment_rows.append(dict(zip(segment_columns,
                                             (segment_url, segment_digest, captured_at,
                                              segment, bedrooms, *row))))
        for row in connection.execute(
            """SELECT release_month, median_asking_ngn, typical_low_ngn,
                      typical_high_ngn, listing_count, month_change_pct,
                      released_at, reconstructed
               FROM market_month_observations WHERE source_id = 'npc_market'
                 AND source_url = ? AND content_sha256 = ? ORDER BY release_month""",
            (segment_url, segment_digest),
        ):
            segment_month_rows.append(dict(zip(segment_month_columns,
                                               (segment_url, segment_digest, captured_at,
                                                segment, bedrooms, *row))))
    return _release(
        output_root=output_root, product="lagos_market_areas", source_id="npc_market",
        datasets={"areas.csv": (columns, rows),
                  "monthly.csv": (monthly_columns, monthly_rows),
                  "segments.csv": (segment_columns, segment_rows),
                  "segment_monthly.csv": (segment_month_columns, segment_month_rows)},
        metadata={
            "as_of": month,
            "source_url": source_url,
            "source_capture_sha256": digest,
            "source_capture_fetched_at": base_capture[0] if base_capture else None,
            "license": "CC BY 4.0 for published Market Data",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution": "Nigeria Property Centre House Price Index",
            "metric_definition": "Median advertised asking price; not completed sale price",
            "quality": {
                "area_rows": len(rows),
                "monthly_rows": len(monthly_rows),
                "segment_area_rows": len(segment_rows),
                "segment_monthly_rows": len(segment_month_rows),
                "missing_listing_count": sum(r["listing_count"] is None for r in rows),
                "missing_month_change": sum(r["month_change_pct"] is None for r in rows),
            },
        },
        s3_bucket=s3_bucket,
        parquet=parquet,
    )


def publish_listings(
    connection: sqlite3.Connection, source_id: str, output_root: Path, *,
    for_training: bool = False, s3_bucket: str | None = None, parquet: bool = False,
) -> Path:
    require_rights(connection, source_id, training=for_training)
    rights = connection.execute(
        "SELECT evidence_ref, evidence_sha256 FROM source_rights WHERE source_id = ?",
        (source_id,),
    ).fetchone()
    observations = listing_history(connection, source_id)
    if not observations:
        raise ValueError(f"No listing observations for {source_id}")
    sightings = {
        row[0]: (row[1], row[2]) for row in connection.execute(
            """SELECT source_record_id, MIN(observed_at), MAX(observed_at)
               FROM listing_sightings WHERE source_id = ? GROUP BY source_record_id""",
            (source_id,),
        )
    }
    history: dict[str, list[dict]] = {}
    for observation in observations:
        history.setdefault(observation["source_record_id"], []).append(observation)
    current = []
    changes = []
    for listing_id, versions in history.items():
        latest = versions[-1].copy()
        first_seen, last_seen = sightings.get(listing_id, (versions[0]["observed_at"], latest["observed_at"]))
        latest["source_id"] = source_id
        latest["first_seen_at"] = first_seen
        latest["last_seen_at"] = last_seen
        current.append(latest)
        for previous, newer in zip(versions, versions[1:]):
            for field in ("asking_price_ngn", "status"):
                if previous[field] != newer[field]:
                    changes.append({
                        "source_id": source_id,
                        "source_record_id": listing_id,
                        "changed_at": newer["observed_at"],
                        "field": field,
                        "old_value": previous[field],
                        "new_value": newer[field],
                        "capture_sha256": newer["capture_sha256"],
                    })
    current.sort(key=lambda row: row["source_record_id"])
    changes.sort(key=lambda row: (row["changed_at"], row["source_record_id"], row["field"]))
    as_of = datetime.now(timezone.utc).isoformat()
    for row in current:
        row["is_stale"] = is_stale(row["last_seen_at"], datetime.fromisoformat(as_of))
    current_columns = ["source_id", "source_record_id", "status", "is_stale", "asking_price_ngn",
                       "address_raw", "area", "property_type", "beds", "baths",
                       "listing_url", "listed_at", "latitude", "longitude",
                       "floor_area_sqm",
                       "first_seen_at", "last_seen_at", "capture_sha256"]
    change_columns = ["source_id", "source_record_id", "changed_at", "field",
                      "old_value", "new_value", "capture_sha256"]
    signals = [score_listing(row) for row in listing_signals(connection, source_id, as_of)]
    signal_columns = ["source_id", "source_record_id", "as_of", "status",
                      "asking_price_ngn", "area", "property_type", "beds",
                      "first_seen_at", "last_seen_at", "is_stale", "days_observed",
                      "price_change_count", "price_change_pct", "comparable_count",
                      "comparable_median_asking_ngn", "below_comparable_median_pct",
                      "coordinate_precision", "opportunity_score", "score_confidence",
                      "score_reasons"]
    return _release(
        output_root=output_root, product="lagos_sale_listings", source_id=source_id,
        datasets={"current.csv": (current_columns, current),
                  "changes.csv": (change_columns, changes),
                  "signals.csv": (signal_columns, signals)},
        metadata={
            "as_of": as_of,
            "rights_evidence_ref": rights[0],
            "rights_evidence_sha256": rights[1],
            "training_use_allowed_for_this_release": for_training,
            "metric_definition": "Advertised asking-price opportunity screen; no confirmed sale prices or valuation",
            "quality": {
                "current_listings": len(current),
                "signals_with_comparable_median": sum(
                    row["comparable_median_asking_ngn"] is not None for row in signals
                ),
                "change_events": len(changes),
                "missing_address": sum(not row["address_raw"] for row in current),
                "missing_beds": sum(row["beds"] is None for row in current),
                "missing_baths": sum(row["baths"] is None for row in current),
                "missing_listing_url": sum(not row["listing_url"] for row in current),
                "missing_coordinates": sum(
                    row["latitude"] is None or row["longitude"] is None for row in current
                ),
                "source_coverage": "Unknown until measured against an independent inventory",
            },
        },
        s3_bucket=s3_bucket,
        parquet=parquet,
    )
