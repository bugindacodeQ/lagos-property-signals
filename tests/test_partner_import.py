from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from property_signals.ingest.partner_feed import import_partner_csv
from property_signals.storage import connect


def test_duplicate_ids_in_one_feed_do_not_leave_partial_listing_rows():
    feed = Path("feed.csv")
    body = (
        "source_record_id,status,asking_price_ngn,area,property_type\n"
        "A1,active,1000000,Ikeja,flat\n"
        "A1,active,1100000,Ikeja,flat\n"
    ).encode("utf-8")
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("agency", "agreement", "hash", 1, 0,
             (date.today() - timedelta(days=1)).isoformat(), None, "now"),
        )
        with patch.object(Path, "read_bytes", return_value=body):
            with pytest.raises(ValueError, match="Duplicate source_record_id"):
                import_partner_csv(connection, source_id="agency", path=feed,
                                   raw_dir=Path("unused"))
        assert connection.execute("SELECT COUNT(*) FROM listing_observations").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM listing_sightings").fetchone()[0] == 0
