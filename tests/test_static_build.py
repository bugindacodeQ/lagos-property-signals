from dashboard import build_static


def test_build_keeps_existing_lga_map_without_boundary_warehouse(tmp_path, monkeypatch):
    map_path = tmp_path / "data" / "lagos-lgas.geojson"
    map_path.parent.mkdir()
    map_path.write_bytes(b'{"type":"FeatureCollection","features":[]}')
    monkeypatch.setattr(build_static, "DEFAULT_DB", tmp_path / "missing.sqlite")
    build_static.build(tmp_path)
    assert map_path.read_bytes() == b'{"type":"FeatureCollection","features":[]}'
