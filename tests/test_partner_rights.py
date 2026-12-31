from datetime import date, timedelta
from pathlib import Path

import pytest

from property_signals.ingest.partner_feed import require_rights
from property_signals.storage import connect


def test_export_rights_fail_closed_and_distinguish_training():
    today = date.today()
    with connect(Path(":memory:")) as connection:
        with pytest.raises(PermissionError):
            require_rights(connection, "agency_a")
        connection.execute(
            """INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            ("agency_a", "signed-agreement-1", "abc", 1, 0,
             (today - timedelta(days=1)).isoformat(),
             (today + timedelta(days=1)).isoformat(), "now"),
        )
        require_rights(connection, "agency_a")
        with pytest.raises(PermissionError):
            require_rights(connection, "agency_a", training=True)
        connection.execute(
            "UPDATE source_rights SET valid_until = ? WHERE source_id = ?",
            ((today - timedelta(days=1)).isoformat(), "agency_a"),
        )
        with pytest.raises(PermissionError):
            require_rights(connection, "agency_a")
