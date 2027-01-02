from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from property_signals.publish import publish_listings
from property_signals.storage import connect


def test_listing_release_has_latest_state_and_price_change():
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("agency", "agreement-1", "evidence-hash", 1, 0,
             (date.today() - timedelta(days=1)).isoformat(), None, "now"),
        )
        connection.executemany(
            """INSERT INTO listing_observations
               (source_id, source_record_id, row_sha256, capture_sha256, observed_at,
                status, asking_price_ngn, address_raw, area, property_type, beds, baths)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("agency", "A1", "row-1", "capture-1", "2026-12-01T00:00:00+00:00",
                 "active", 100, None, "Ikeja", "flat", 2, 1),
                ("agency", "A1", "row-2", "capture-2", "2026-12-02T00:00:00+00:00",
                 "active", 90, None, "Ikeja", "flat", 2, 1),
            ],
        )
        connection.executemany(
                "INSERT INTO listing_sightings (source_id, source_record_id, observed_at, capture_sha256) VALUES (?, ?, ?, ?)",
            [("agency", "A1", "2026-12-01T00:00:00+00:00", "capture-1"),
             ("agency", "A1", "2026-12-03T00:00:00+00:00", "capture-2")],
        )
        with patch("property_signals.publish._release") as release:
            publish_listings(connection, "agency", Path("unused"))
        datasets = release.call_args.kwargs["datasets"]
        current = datasets["current.csv"][1]
        changes = datasets["changes.csv"][1]
        assert len(current) == 1
        assert current[0]["asking_price_ngn"] == 90
        assert current[0]["last_seen_at"] == "2026-12-03T00:00:00+00:00"
        assert current[0]["is_stale"] is True
        assert datasets["signals.csv"][1][0]["is_stale"] is True
        assert [(event["field"], event["old_value"], event["new_value"])
                for event in changes] == [("asking_price_ngn", 100, 90)]
