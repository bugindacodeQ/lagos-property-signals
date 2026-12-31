from datetime import date, timedelta
from pathlib import Path

from property_signals.ops import health_report
from property_signals.storage import connect


def test_listing_readiness_requires_rights_for_same_source():
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("licensed_source", "grant", "abc", 1, 0,
             (date.today() - timedelta(days=1)).isoformat(), None, "now"),
        )
        connection.execute(
            """INSERT INTO listing_observations
               (source_id, source_record_id, row_sha256, capture_sha256, observed_at,
                status, asking_price_ngn, area, property_type)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("unlicensed_source", "1", "row", "capture", "now", "active", 1, "Ikeja", "flat"),
        )
        report = health_report(connection)
    assert report["listing_rows"] == 1
    assert report["current_listing_grants"] == 1
    assert report["eligible_listing_rows"] == 0
    assert not report["listing_product_ready"]
