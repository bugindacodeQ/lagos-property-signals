from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager

from property_signals.api import changes as changes_api
from property_signals.features.history import listing_history
from property_signals.publish import publish_listings
from property_signals.storage import connect


def test_return_to_old_price_is_preserved_as_a_change():
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("agency", "agreement", "digest", 1, 0,
             (datetime.now().date() - timedelta(days=1)).isoformat(), None, "now"),
        )
        for digest, price in (("r100", 100), ("r80", 80)):
            connection.execute(
                """INSERT INTO listing_observations
                   (source_id, source_record_id, row_sha256, capture_sha256,
                    observed_at, status, asking_price_ngn, area, property_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("agency", "A1", digest, digest, "2026-01-01T00:00:00+00:00",
                 "active", price, "Ikeja", "flat"),
            )
        for day, digest in ((1, "r100"), (2, "r80"), (3, "r100")):
            connection.execute(
                """INSERT INTO listing_sightings
                   (source_id, source_record_id, observed_at, capture_sha256, row_sha256)
                   VALUES (?, ?, ?, ?, ?)""",
                ("agency", "A1", f"2026-01-0{day}T00:00:00+00:00", digest, digest),
            )
        assert [row["asking_price_ngn"] for row in listing_history(connection, "agency")] == [100, 80, 100]
        with patch("property_signals.publish._release") as release:
            publish_listings(connection, "agency", Path("unused"))
        changes = release.call_args.kwargs["datasets"]["changes.csv"][1]
        assert [(row["old_value"], row["new_value"]) for row in changes] == [(100, 80), (80, 100)]

        @contextmanager
        def warehouse():
            yield connection

        with patch("property_signals.api.warehouse", warehouse):
            with patch("property_signals.api.allowed"):
                feed = changes_api("agency", "2026-01-01T00:00:00+00:00", 100, 0, "buyer")
        assert [(item["old_value"], item["new_value"]) for item in feed["items"]] == [(100, 80), (80, 100)]
