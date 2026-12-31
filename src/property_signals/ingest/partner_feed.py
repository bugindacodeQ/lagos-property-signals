"""Ingest a real partner CSV when its redistribution grant is on record."""

import csv
import hashlib
import io
import json
import os
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from property_signals.storage import store_capture
from property_signals.ingest.http import USER_AGENT

REQUIRED_COLUMNS = {
    "source_record_id", "status", "asking_price_ngn", "area", "property_type"
}
ALLOWED_STATUSES = {"active", "under_offer", "sold", "withdrawn", "expired"}


def record_rights(connection: sqlite3.Connection, grant_path: Path) -> dict:
    grant_bytes = grant_path.read_bytes()
    grant = json.loads(grant_bytes)
    required = {"source_id", "evidence_ref", "evidence_path", "reviewed_by",
                "redistribution_allowed", "model_training_allowed", "valid_from"}
    missing = required - grant.keys()
    if missing:
        raise ValueError(f"Grant missing fields: {', '.join(sorted(missing))}")
    if not isinstance(grant["redistribution_allowed"], bool) or not isinstance(
        grant["model_training_allowed"], bool
    ):
        raise ValueError("Grant permissions must be true or false")
    if not grant["evidence_ref"].strip():
        raise ValueError("Grant needs an evidence reference")
    if not grant["reviewed_by"].strip():
        raise ValueError("Grant needs a reviewer")
    evidence_path = Path(grant["evidence_path"])
    if not evidence_path.is_absolute():
        evidence_path = grant_path.parent / evidence_path
    if not evidence_path.is_file():
        raise ValueError(f"Grant evidence file not found: {evidence_path}")
    date.fromisoformat(grant["valid_from"])
    if grant.get("valid_until"):
        date.fromisoformat(grant["valid_until"])
    connection.execute(
        """INSERT INTO source_rights
           (source_id, evidence_ref, evidence_sha256, redistribution_allowed,
            model_training_allowed, valid_from, valid_until, recorded_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(source_id) DO UPDATE SET
           evidence_ref=excluded.evidence_ref,
           evidence_sha256=excluded.evidence_sha256,
           redistribution_allowed=excluded.redistribution_allowed,
           model_training_allowed=excluded.model_training_allowed,
           valid_from=excluded.valid_from,
           valid_until=excluded.valid_until,
           recorded_at=excluded.recorded_at""",
        (grant["source_id"], grant["evidence_ref"],
         hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
         int(grant["redistribution_allowed"]),
         int(grant["model_training_allowed"]), grant["valid_from"],
         grant.get("valid_until"), datetime.now(timezone.utc).isoformat()),
    )
    connection.commit()
    return grant


def require_rights(connection: sqlite3.Connection, source_id: str, *, training: bool = False) -> None:
    row = connection.execute(
        """SELECT redistribution_allowed, model_training_allowed, valid_from, valid_until
           FROM source_rights WHERE source_id = ?""",
        (source_id,),
    ).fetchone()
    today = datetime.now(ZoneInfo("Africa/Lagos")).date().isoformat()
    if row is None or not row[0] or (training and not row[1]) or row[2] > today or (
        row[3] is not None and row[3] < today
    ):
        raise PermissionError(f"No current {'training' if training else 'redistribution'} grant for {source_id}")


def import_partner_csv(
    connection: sqlite3.Connection, *, source_id: str, path: Path, raw_dir: Path,
    s3_bucket: str | None = None,
) -> tuple[int, int]:
    return import_partner_bytes(
        connection, source_id=source_id, body=path.read_bytes(), raw_dir=raw_dir,
        source_url=f"partner-file://{source_id}/{path.name}", s3_bucket=s3_bucket,
    )


def pull_partner_csv(connection: sqlite3.Connection, *, config_path: Path,
                     raw_dir: Path, s3_bucket: str | None = None) -> tuple[int, int]:
    """Poll one explicitly licensed HTTPS CSV feed without recording its secret."""
    config = json.loads(config_path.read_text(encoding="utf-8"))
    source_id = config["source_id"]
    require_rights(connection, source_id)
    url = config["feed_url"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Feed URL must be HTTPS without embedded credentials, query, or fragment")
    headers = {"User-Agent": USER_AGENT, "Accept": "text/csv"}
    auth_env = config.get("authorization_env")
    if auth_env:
        secret = os.environ.get(auth_env)
        if not secret:
            raise ValueError(f"Missing feed authorization environment variable: {auth_env}")
        headers["Authorization"] = secret
    class SameHostRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            destination = urlsplit(newurl)
            if destination.scheme != "https" or destination.hostname != parsed.hostname:
                raise ValueError("Feed redirected outside its HTTPS host")
            return super().redirect_request(request, fp, code, msg, headers, newurl)

    request = Request(url, headers=headers)
    max_bytes = 20 * 1024 * 1024
    with build_opener(SameHostRedirect()).open(request, timeout=45) as response:
        if response.status != 200:
            raise ValueError(f"Feed returned HTTP {response.status}")
        if urlsplit(response.geturl()).hostname != parsed.hostname:
            raise ValueError("Feed redirected to another host")
        body = response.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise ValueError("Feed exceeds 20 MiB limit")
    return import_partner_bytes(
        connection, source_id=source_id, body=body, raw_dir=raw_dir, source_url=url,
        s3_bucket=s3_bucket,
    )


def import_partner_bytes(connection: sqlite3.Connection, *, source_id: str,
                         body: bytes, raw_dir: Path, source_url: str,
                         s3_bucket: str | None = None) -> tuple[int, int]:
    require_rights(connection, source_id)
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")))
    missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"Feed missing columns: {', '.join(sorted(missing))}")
    records = list(reader)
    if not records:
        raise ValueError("Feed has no listing rows")
    prepared = []
    seen_ids = set()
    for line_number, record in enumerate(records, start=2):
        if not record["source_record_id"].strip() or not record["area"].strip():
            raise ValueError(f"Missing ID or area on CSV line {line_number}")
        if record["source_record_id"] in seen_ids:
            raise ValueError(f"Duplicate source_record_id on CSV line {line_number}")
        seen_ids.add(record["source_record_id"])
        if record["status"] not in ALLOWED_STATUSES:
            raise ValueError(f"Unknown status on CSV line {line_number}")
        if not record["property_type"].strip():
            raise ValueError(f"Missing property type on CSV line {line_number}")
        price = int(record["asking_price_ngn"].replace(",", ""))
        if price <= 0:
            raise ValueError(f"Invalid asking price on CSV line {line_number}")
        latitude = float(record["latitude"]) if record.get("latitude") else None
        longitude = float(record["longitude"]) if record.get("longitude") else None
        if (latitude is None) != (longitude is None):
            raise ValueError(f"Latitude and longitude must appear together on CSV line {line_number}")
        if latitude is not None and not -90 <= latitude <= 90:
            raise ValueError(f"Invalid latitude on CSV line {line_number}")
        if longitude is not None and not -180 <= longitude <= 180:
            raise ValueError(f"Invalid longitude on CSV line {line_number}")
        area_sqm = float(record["floor_area_sqm"]) if record.get("floor_area_sqm") else None
        if area_sqm is not None and area_sqm <= 0:
            raise ValueError(f"Invalid floor area on CSV line {line_number}")
        if record.get("listed_at"):
            try:
                datetime.fromisoformat(record["listed_at"])
            except ValueError as exc:
                raise ValueError(f"Invalid listed_at on CSV line {line_number}") from exc
        if record.get("beds") and not 0 <= int(record["beds"]) <= 30:
            raise ValueError(f"Invalid beds on CSV line {line_number}")
        if record.get("baths") and not 0 <= float(record["baths"]) <= 50:
            raise ValueError(f"Invalid baths on CSV line {line_number}")
        row_sha = hashlib.sha256(
            json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        prepared.append((record, price, row_sha, latitude, longitude, area_sqm))

    capture = store_capture(
        connection, raw_dir=raw_dir, source_url=source_url,
        status_code=200, content_type="text/csv", body=body, source_id=source_id,
        s3_bucket=s3_bucket,
    )
    inserted = 0
    try:
        connection.execute("SAVEPOINT partner_import")
        for record, price, row_sha, latitude, longitude, area_sqm in prepared:
            connection.execute(
            """INSERT INTO listing_sightings
               (source_id, source_record_id, observed_at, capture_sha256, row_sha256)
               VALUES (?, ?, ?, ?, ?)""",
            (source_id, record["source_record_id"],
             capture["fetched_at"], capture["sha256"], row_sha),
        )
            cursor = connection.execute(
            """INSERT OR IGNORE INTO listing_observations
               (source_id, source_record_id, row_sha256, capture_sha256, observed_at,
               status, asking_price_ngn, address_raw, area, property_type, beds, baths,
               listing_url, listed_at, latitude, longitude, floor_area_sqm)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source_id, record["source_record_id"], row_sha, capture["sha256"],
             capture["fetched_at"], record["status"], price,
             record.get("address_raw") or None, record["area"],
             record["property_type"], int(record["beds"]) if record.get("beds") else None,
             float(record["baths"]) if record.get("baths") else None,
             record.get("listing_url") or None, record.get("listed_at") or None,
             latitude, longitude, area_sqm),
        )
            inserted += cursor.rowcount
        connection.execute("RELEASE SAVEPOINT partner_import")
    except Exception:
        connection.execute("ROLLBACK TO SAVEPOINT partner_import")
        connection.execute("RELEASE SAVEPOINT partner_import")
        raise
    connection.commit()
    return len(records), inserted
