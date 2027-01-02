from pathlib import Path

from property_signals.features.listings import listing_signals
from property_signals.storage import connect


def test_signals_do_not_see_future_prices_and_require_enough_comparables():
    with connect(Path(":memory:")) as connection:
        for index in range(7):
            listing_id = f"A{index}"
            connection.execute(
                """INSERT INTO listing_observations
                   (source_id, source_record_id, row_sha256, capture_sha256,
                    observed_at, status, asking_price_ngn, area, property_type, beds)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("agency", listing_id, f"r{index}", "capture",
                 "2026-01-01T00:00:00+00:00", "active", 100 + index * 10,
                 "Ikeja", "flat", 2),
            )
            connection.execute(
                "INSERT INTO listing_sightings (source_id, source_record_id, observed_at, capture_sha256) VALUES (?, ?, ?, ?)",
                ("agency", listing_id, "2026-01-01T00:00:00+00:00", "capture"),
            )
        connection.execute(
            """INSERT INTO listing_observations
               (source_id, source_record_id, row_sha256, capture_sha256,
                observed_at, status, asking_price_ngn, area, property_type, beds)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("agency", "A0", "future", "future-capture", "2026-02-01T00:00:00+00:00",
             "active", 50, "Ikeja", "flat", 2),
        )
        connection.execute(
            """INSERT INTO listing_sightings
               (source_id, source_record_id, observed_at, capture_sha256, row_sha256)
               VALUES (?, ?, ?, ?, ?)""",
            ("agency", "A0", "2026-02-01T00:00:00+00:00", "future-capture", "future"),
        )
        early = listing_signals(connection, "agency", "2026-01-02T00:00:00+00:00")
        assert early[0]["asking_price_ngn"] == 100
        assert early[0]["comparable_count"] == 6
        assert early[0]["comparable_median_asking_ngn"] == 135
        later = listing_signals(connection, "agency", "2026-02-02T00:00:00+00:00")
        assert later[0]["asking_price_ngn"] == 50
        assert later[0]["price_change_count"] == 1
