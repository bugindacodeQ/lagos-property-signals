"""Versioned Lagos administrative boundaries from the open geoBoundaries release."""

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from property_signals.ingest.http import fetch
from property_signals.storage import store_capture

SOURCE_ID = "geoboundaries_nga"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
SOURCE_URL = "https://www.geoboundaries.org/"
FILES = {
    1: ("https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/NGA/ADM1/geoBoundaries-NGA-ADM1_simplified.geojson",
        "edd28050c7f1ae40471424605f74e4d2df83502e4f301089761ae18f8ae2fbbf"),
    2: ("https://media.githubusercontent.com/media/wmgeolab/geoBoundaries/main/releaseData/gbOpen/NGA/ADM2/geoBoundaries-NGA-ADM2_simplified.geojson",
        "daac9ba2c98f0d8984085c8a5b3a5301fca362f3ca37e6ac7dfcc7633719fc1d"),
}


def _rings(geometry: dict) -> list:
    if geometry["type"] == "Polygon":
        return geometry["coordinates"]
    if geometry["type"] == "MultiPolygon":
        return [ring for polygon in geometry["coordinates"] for ring in polygon]
    raise ValueError("Unexpected boundary geometry")


def _in_ring(point: tuple[float, float], ring: list) -> bool:
    x, y = point
    inside = False
    for index, (x1, y1) in enumerate(ring):
        x2, y2 = ring[index - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _in_polygon(point: tuple[float, float], geometry: dict) -> bool:
    polygons = ([geometry["coordinates"]] if geometry["type"] == "Polygon"
                else geometry["coordinates"])
    return any(_in_ring(point, polygon[0]) and not any(
        _in_ring(point, hole) for hole in polygon[1:]) for polygon in polygons)


def select_lagos_lgas(states: dict, lgas: dict) -> list[dict]:
    lagos = next(feature for feature in states["features"]
                 if feature["properties"].get("shapeISO") == "NG-LA")
    selected = []
    for feature in lgas["features"]:
        outer = max(_rings(feature["geometry"]), key=len)
        point = (sum(x for x, _ in outer) / len(outer),
                 sum(y for _, y in outer) / len(outer))
        if _in_polygon(point, lagos["geometry"]):
            selected.append(feature)
    if len(selected) != 20 or len({f["properties"]["shapeID"] for f in selected}) != 20:
        raise ValueError(f"Expected 20 distinct Lagos LGAs; found {len(selected)}")
    return selected


def refresh_boundaries(connection: sqlite3.Connection, raw_dir: Path,
                       *, s3_bucket: str | None = None) -> dict:
    documents = {}
    captures = {}
    for level, (url, expected_sha) in FILES.items():
        status, content_type, body = fetch(url, timeout=90)
        actual_sha = hashlib.sha256(body).hexdigest()
        if status != 200 or actual_sha != expected_sha:
            raise ValueError(f"Boundary source changed at ADM{level}; review version and license")
        document = json.loads(body)
        if document.get("type") != "FeatureCollection":
            raise ValueError(f"Invalid ADM{level} GeoJSON")
        documents[level] = document
        captures[level] = store_capture(
            connection, raw_dir=raw_dir, source_url=url, status_code=status,
            content_type=content_type, body=body, s3_bucket=s3_bucket, source_id=SOURCE_ID,
        )
    lagos_state = next(f for f in documents[1]["features"]
                       if f["properties"].get("shapeISO") == "NG-LA")
    selected = [(1, lagos_state)] + [
        (2, feature) for feature in select_lagos_lgas(documents[1], documents[2])
    ]
    captured_at = datetime.now(timezone.utc).isoformat()
    for level, feature in selected:
        connection.execute(
            """INSERT OR IGNORE INTO geo_boundaries
               (source_id, admin_level, shape_id, name, geometry_json, content_sha256, captured_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (SOURCE_ID, level, feature["properties"]["shapeID"],
             feature["properties"]["shapeName"], json.dumps(feature["geometry"], separators=(",", ":")),
             captures[level]["sha256"], captured_at),
        )
    connection.commit()
    return {"state_count": 1, "lga_count": 20,
            "sha256": {f"ADM{level}": capture["sha256"] for level, capture in captures.items()}}


def lagos_feature_collection(connection: sqlite3.Connection, level: int) -> dict:
    if level not in (1, 2):
        raise ValueError("admin_level must be 1 or 2")
    sha = connection.execute(
        """SELECT content_sha256 FROM geo_boundaries
           WHERE source_id = ? AND admin_level = ? ORDER BY captured_at DESC LIMIT 1""",
        (SOURCE_ID, level),
    ).fetchone()
    rows = [] if sha is None else connection.execute(
        """SELECT shape_id, name, geometry_json FROM geo_boundaries
           WHERE source_id = ? AND admin_level = ? AND content_sha256 = ? ORDER BY name""",
        (SOURCE_ID, level, sha[0]),
    ).fetchall()
    return {"type": "FeatureCollection", "source_id": SOURCE_ID,
            "attribution": "geoBoundaries / GRID3", "source_url": SOURCE_URL,
            "license_url": LICENSE_URL, "content_sha256": sha[0] if sha else None,
            "features": [{"type": "Feature", "properties": {"shapeID": shape_id,
                          "shapeName": name, "admin_level": level}, "geometry": json.loads(geometry)}
                         for shape_id, name, geometry in rows]}
