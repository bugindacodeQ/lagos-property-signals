import json
from pathlib import Path
import pytest

from property_signals.ingest.geoboundaries import lagos_feature_collection, select_lagos_lgas
from property_signals.storage import connect


def test_real_source_selects_lagos_lgas():
    root = Path(__file__).resolve().parents[1] / ".tmp"
    state_path, lga_path = root / "NGA-ADM1.geojson", root / "NGA-ADM2.geojson"
    if not state_path.exists() or not lga_path.exists():
        pytest.skip("Downloaded source files are intentionally not committed")
    states, lgas = json.loads(state_path.read_bytes()), json.loads(lga_path.read_bytes())
    selected = select_lagos_lgas(states, lgas)
    assert len(selected) == 20
    assert {feature["properties"]["shapeName"] for feature in selected} >= {"Ikeja", "Lagos Island", "Epe"}


def test_boundary_collection_is_source_attributed():
    with connect(Path(":memory:")) as connection:
        connection.execute(
            "INSERT INTO geo_boundaries VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("geoboundaries_nga", 2, "shape-1", "Ikeja",
             json.dumps({"type": "Polygon", "coordinates": []}), "abc", "2026-01-01T00:00:00+00:00"),
        )
        result = lagos_feature_collection(connection, 2)
    assert result["content_sha256"] == "abc"
    assert result["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    assert result["features"][0]["properties"]["shapeName"] == "Ikeja"
