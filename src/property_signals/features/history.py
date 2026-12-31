"""Reconstruct every observed listing state, including a return to an older state."""

import sqlite3


def listing_history(connection: sqlite3.Connection, source_id: str,
                    as_of: str | None = None) -> list[dict]:
    cursor = connection.execute(
        """SELECT s.source_record_id, s.observed_at, o.status, o.asking_price_ngn,
                  o.address_raw, o.area, o.property_type, o.beds, o.baths,
                  o.listing_url, o.listed_at, o.latitude, o.longitude,
                  o.floor_area_sqm, s.capture_sha256, o.row_sha256
           FROM listing_sightings s
           JOIN listing_observations o ON o.source_id = s.source_id
             AND o.source_record_id = s.source_record_id
             AND (o.row_sha256 = s.row_sha256 OR
                  (s.row_sha256 IS NULL AND o.capture_sha256 = s.capture_sha256))
           WHERE s.source_id = ? AND (? IS NULL OR s.observed_at <= ?)
           ORDER BY s.source_record_id, s.observed_at, o.row_sha256""",
        (source_id, as_of, as_of),
    )
    fields = [item[0] for item in cursor.description]
    return [dict(zip(fields, row)) for row in cursor]
