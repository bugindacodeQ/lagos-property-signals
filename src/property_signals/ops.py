"""Operational checks for source freshness and product readiness."""

import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

BASE_URL = "https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos"


def health_report(connection: sqlite3.Connection, *, max_market_age_hours: float = 48) -> dict:
    capture = connection.execute(
        """SELECT fetched_at, content_sha256 FROM captures
           WHERE source_id = 'npc_market' AND source_url = ?
           ORDER BY id DESC LIMIT 1""", (BASE_URL,),
    ).fetchone()
    age_hours = None
    market_rows = 0
    if capture:
        age_hours = round(
            (datetime.now(timezone.utc) - datetime.fromisoformat(capture[0])).total_seconds() / 3600,
            2,
        )
        market_rows = connection.execute(
            """SELECT COUNT(*) FROM market_area_observations
               WHERE source_id = 'npc_market' AND source_url = ? AND content_sha256 = ?""",
            (BASE_URL, capture[1]),
        ).fetchone()[0]
    listing_rows = connection.execute("SELECT COUNT(*) FROM listing_observations").fetchone()[0]
    rights_count = connection.execute(
        """SELECT COUNT(*) FROM source_rights WHERE redistribution_allowed = 1
           AND valid_from <= ? AND (valid_until IS NULL OR valid_until >= ?)""",
        (datetime.now(ZoneInfo("Africa/Lagos")).date().isoformat(),) * 2,
    ).fetchone()[0]
    eligible_listing_rows = connection.execute(
        """SELECT COUNT(*) FROM listing_observations l JOIN source_rights r
           ON l.source_id = r.source_id
           WHERE r.redistribution_allowed = 1 AND r.valid_from <= ?
           AND (r.valid_until IS NULL OR r.valid_until >= ?)""",
        (datetime.now(ZoneInfo("Africa/Lagos")).date().isoformat(),) * 2,
    ).fetchone()[0]
    return {
        "market_capture_at": capture[0] if capture else None,
        "market_capture_age_hours": age_hours,
        "market_area_rows": market_rows,
        "market_healthy": age_hours is not None and 0 <= age_hours <= max_market_age_hours and market_rows >= 20,
        "listing_rows": listing_rows,
        "current_listing_grants": rights_count,
        "eligible_listing_rows": eligible_listing_rows,
        "listing_product_ready": eligible_listing_rows > 0,
    }
