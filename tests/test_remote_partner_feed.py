import json
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from property_signals.ingest.partner_feed import pull_partner_csv
from property_signals.storage import connect


def test_remote_feed_never_fetches_without_redistribution_rights():
    config = json.dumps({"source_id": "agency", "feed_url": "https://agency.example/feed.csv"})
    with connect(Path(":memory:")) as connection:
        with patch.object(Path, "read_text", return_value=config), patch(
            "property_signals.ingest.partner_feed.build_opener"
        ) as opener:
            with pytest.raises(PermissionError):
                pull_partner_csv(connection, config_path=Path("feed.json"), raw_dir=Path("unused"))
            opener.assert_not_called()


def test_remote_feed_rejects_credentials_in_url():
    config = json.dumps({"source_id": "agency", "feed_url": "https://agency.example/feed.csv?token=secret"})
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("agency", "agreement", "hash", 1, 0,
             (date.today() - timedelta(days=1)).isoformat(), None, "now"),
        )
        with patch.object(Path, "read_text", return_value=config), patch(
            "property_signals.ingest.partner_feed.build_opener"
        ) as opener:
            with pytest.raises(ValueError, match="without embedded credentials"):
                pull_partner_csv(connection, config_path=Path("feed.json"), raw_dir=Path("unused"))
            opener.assert_not_called()
