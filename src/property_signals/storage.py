"""Capture manifest and immutable local raw-object storage."""

import hashlib
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS captures (
            id INTEGER PRIMARY KEY,
            source_url TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            status_code INTEGER NOT NULL,
            content_type TEXT,
            content_sha256 TEXT NOT NULL,
            byte_count INTEGER NOT NULL,
            local_path TEXT NOT NULL,
            s3_uri TEXT,
            source_id TEXT
        )"""
    )
    columns = {row[1] for row in connection.execute("PRAGMA table_info(captures)")}
    if "source_id" not in columns:
        connection.execute("ALTER TABLE captures ADD COLUMN source_id TEXT")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_captures_url_time ON captures(source_url, fetched_at)"
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS geo_boundaries (
            source_id TEXT NOT NULL,
            admin_level INTEGER NOT NULL,
            shape_id TEXT NOT NULL,
            name TEXT NOT NULL,
            geometry_json TEXT NOT NULL,
            content_sha256 TEXT NOT NULL,
            captured_at TEXT NOT NULL,
            PRIMARY KEY (source_id, admin_level, shape_id, content_sha256)
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS sources (
            source_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            source_type TEXT NOT NULL,
            config_json TEXT NOT NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS discovery_queue (
            source_id TEXT NOT NULL,
            url TEXT NOT NULL,
            discovered_from TEXT,
            discovered_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            last_error TEXT,
            PRIMARY KEY (source_id, url),
            FOREIGN KEY (source_id) REFERENCES sources(source_id)
        )"""
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_discovery_status ON discovery_queue(source_id, status)"
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS market_area_observations (
            source_id TEXT NOT NULL,
            source_url TEXT NOT NULL,
            content_sha256 TEXT NOT NULL,
            release_month TEXT NOT NULL,
            area TEXT NOT NULL,
            median_asking_ngn INTEGER NOT NULL,
            typical_low_ngn INTEGER,
            typical_high_ngn INTEGER,
            listing_count INTEGER,
            month_change_pct REAL,
            parsed_at TEXT NOT NULL,
            PRIMARY KEY (source_id, content_sha256, area)
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS market_month_observations (
            source_id TEXT NOT NULL,
            source_url TEXT NOT NULL,
            content_sha256 TEXT NOT NULL,
            release_month TEXT NOT NULL,
            median_asking_ngn INTEGER NOT NULL,
            typical_low_ngn INTEGER,
            typical_high_ngn INTEGER,
            listing_count INTEGER,
            month_change_pct REAL,
            released_at TEXT,
            reconstructed INTEGER NOT NULL,
            parsed_at TEXT NOT NULL,
            PRIMARY KEY (source_id, content_sha256, release_month)
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS source_rights (
            source_id TEXT PRIMARY KEY,
            evidence_ref TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL,
            redistribution_allowed INTEGER NOT NULL,
            model_training_allowed INTEGER NOT NULL,
            valid_from TEXT NOT NULL,
            valid_until TEXT,
            recorded_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS api_clients (
            client_id TEXT PRIMARY KEY,
            key_sha256 TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS api_client_sources (
            client_id TEXT NOT NULL,
            source_id TEXT NOT NULL,
            PRIMARY KEY (client_id, source_id),
            FOREIGN KEY (client_id) REFERENCES api_clients(client_id)
        )"""
    )
    connection.execute(
        """CREATE TABLE IF NOT EXISTS listing_observations (
            source_id TEXT NOT NULL,
            source_record_id TEXT NOT NULL,
            row_sha256 TEXT NOT NULL,
            capture_sha256 TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            status TEXT NOT NULL,
            asking_price_ngn INTEGER NOT NULL,
            address_raw TEXT,
            area TEXT NOT NULL,
            property_type TEXT NOT NULL,
            beds INTEGER,
            baths REAL,
            listing_url TEXT,
            listed_at TEXT,
            latitude REAL,
            longitude REAL,
            floor_area_sqm REAL,
            PRIMARY KEY (source_id, source_record_id, row_sha256)
        )"""
    )
    listing_columns = {row[1] for row in connection.execute("PRAGMA table_info(listing_observations)")}
    for column, sql_type in (
        ("listing_url", "TEXT"), ("listed_at", "TEXT"),
        ("latitude", "REAL"), ("longitude", "REAL"),
        ("floor_area_sqm", "REAL"),
    ):
        if column not in listing_columns:
            connection.execute(f"ALTER TABLE listing_observations ADD COLUMN {column} {sql_type}")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS listing_sightings (
            source_id TEXT NOT NULL,
            source_record_id TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            capture_sha256 TEXT NOT NULL,
            row_sha256 TEXT,
            PRIMARY KEY (source_id, source_record_id, observed_at)
        )"""
    )
    sighting_columns = {row[1] for row in connection.execute("PRAGMA table_info(listing_sightings)")}
    if "row_sha256" not in sighting_columns:
        connection.execute("ALTER TABLE listing_sightings ADD COLUMN row_sha256 TEXT")
    return connection


def store_capture(
    connection: sqlite3.Connection,
    *,
    raw_dir: Path,
    source_url: str,
    status_code: int,
    content_type: str | None,
    body: bytes,
    s3_bucket: str | None = None,
    source_id: str | None = None,
) -> dict:
    digest = hashlib.sha256(body).hexdigest()
    object_path = raw_dir / "sha256" / digest
    object_path.parent.mkdir(parents=True, exist_ok=True)
    if not object_path.exists():
        temporary_path = object_path.with_name(f"{digest}.{uuid.uuid4().hex}.tmp")
        try:
            temporary_path.write_bytes(body)
            os.replace(temporary_path, object_path)
        finally:
            temporary_path.unlink(missing_ok=True)
    elif hashlib.sha256(object_path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Raw object failed SHA-256 integrity check: {object_path}")

    s3_uri = None
    if s3_bucket:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("Install the S3 extra: pip install -e '.[s3]'") from exc
        key = f"raw/sha256/{digest}"
        boto3.client("s3").put_object(
            Bucket=s3_bucket,
            Key=key,
            Body=body,
            ContentType=content_type or "application/octet-stream",
        )
        s3_uri = f"s3://{s3_bucket}/{key}"

    fetched_at = datetime.now(timezone.utc).isoformat()
    connection.execute(
        """INSERT INTO captures
           (source_url, fetched_at, status_code, content_type, content_sha256,
            byte_count, local_path, s3_uri, source_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (source_url, fetched_at, status_code, content_type, digest,
         len(body), str(object_path), s3_uri, source_id),
    )
    connection.commit()
    return {"sha256": digest, "bytes": len(body), "path": str(object_path),
            "s3_uri": s3_uri, "fetched_at": fetched_at}


def latest_capture(
    connection: sqlite3.Connection, source_id: str, source_url: str | None = None
) -> tuple[str, str, str, str] | None:
    return connection.execute(
        """SELECT source_url, content_sha256, local_path, fetched_at FROM captures
           WHERE source_id = ? AND (? IS NULL OR source_url = ?)
           ORDER BY id DESC LIMIT 1""",
        (source_id, source_url, source_url),
    ).fetchone()


def insert_market_areas(
    connection: sqlite3.Connection,
    *,
    source_id: str,
    source_url: str,
    content_sha256: str,
    release_month: str,
    records: list[dict],
) -> int:
    parsed_at = datetime.now(timezone.utc).isoformat()
    inserted = 0
    for record in records:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO market_area_observations
               (source_id, source_url, content_sha256, release_month, area,
                median_asking_ngn, typical_low_ngn, typical_high_ngn,
                listing_count, month_change_pct, parsed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source_id, source_url, content_sha256, release_month,
             record["area"], record["median_asking_ngn"],
             record["typical_low_ngn"], record["typical_high_ngn"],
             record["listing_count"], record["month_change_pct"], parsed_at),
        )
        inserted += cursor.rowcount
    connection.commit()
    return inserted


def insert_market_months(
    connection: sqlite3.Connection, *, source_id: str, source_url: str,
    content_sha256: str, records: list[dict],
) -> int:
    parsed_at = datetime.now(timezone.utc).isoformat()
    inserted = 0
    for record in records:
        cursor = connection.execute(
            """INSERT OR IGNORE INTO market_month_observations
               (source_id, source_url, content_sha256, release_month, median_asking_ngn,
                typical_low_ngn, typical_high_ngn, listing_count, month_change_pct,
                released_at, reconstructed, parsed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source_id, source_url, content_sha256, record["release_month"],
             record["median_asking_ngn"], record["typical_low_ngn"],
             record["typical_high_ngn"], record["listing_count"],
             record["month_change_pct"], record["released_at"],
             int(record["reconstructed"]), parsed_at),
        )
        inserted += cursor.rowcount
    connection.commit()
    return inserted
