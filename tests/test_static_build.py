import json
from datetime import datetime, timezone
from pathlib import Path

from dashboard import build_static


def test_build_keeps_existing_lga_map_without_boundary_warehouse(tmp_path, monkeypatch):
    release = Path(__file__).resolve().parents[1] / "public" / "releases" / "f1ac12b6f260c8226b18"
    manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    manifest["source_capture_fetched_at"] = datetime.now(timezone.utc).isoformat()
    monkeypatch.setattr(build_static, "current_release", lambda: (release, manifest))
    monkeypatch.setattr(build_static, "catalog", lambda: {"release_id": manifest["release_id"]})
    map_path = tmp_path / "data" / "lagos-lgas.geojson"
    map_path.parent.mkdir()
    map_path.write_bytes(b'{"type":"FeatureCollection","features":[]}')
    monkeypatch.setattr(build_static, "DEFAULT_DB", tmp_path / "missing.sqlite")
    build_static.build(tmp_path)
    assert map_path.read_bytes() == b'{"type":"FeatureCollection","features":[]}'
