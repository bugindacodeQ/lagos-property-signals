"""Local market-data storefront backed by verified, versioned releases."""

import csv
import hashlib
import io
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response

from property_signals.config import DATA_DIR
from property_signals.config import DEFAULT_DB
from property_signals.ingest.geoboundaries import lagos_feature_collection
from property_signals.storage import connect

APP_DIR = Path(__file__).resolve().parent
RELEASE_ROOT = DATA_DIR / "releases" / "lagos_market_areas" / "npc_market"
app = FastAPI(title="Lagos Property Signals Portal")


def current_release() -> tuple[Path, dict]:
    candidates = []
    if RELEASE_ROOT.is_dir():
        for folder in RELEASE_ROOT.iterdir():
            manifest_path = folder / "manifest.json"
            if folder.is_dir() and manifest_path.is_file():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest.get("product") == "lagos_market_areas" and manifest.get("source_id") == "npc_market":
                    candidates.append((manifest["created_at"], folder, manifest))
    if not candidates:
        raise HTTPException(status_code=503, detail="No published market release is available")
    _, folder, manifest = max(candidates, key=lambda item: item[0])
    return folder, manifest


def verified_file(folder: Path, manifest: dict, name: str) -> Path:
    info = manifest.get("files", {}).get(name)
    if info is None or name not in {"areas.csv", "segments.csv", "monthly.csv",
                                     "segment_monthly.csv", "areas.parquet", "segments.parquet",
                                     "monthly.parquet", "segment_monthly.parquet"}:
        raise HTTPException(status_code=404, detail="Dataset file is unavailable")
    path = folder / name
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
        raise HTTPException(status_code=503, detail="Release integrity check failed")
    return path


@app.get("/")
def home():
    return FileResponse(APP_DIR / "portal.html")


@app.get("/portal.css")
def css():
    return FileResponse(APP_DIR / "portal.css", media_type="text/css")


@app.get("/portal.js")
def js():
    return FileResponse(APP_DIR / "portal.js", media_type="text/javascript")


@app.get("/api/catalog")
def catalog():
    _, manifest = current_release()
    return {
        "product": "Lagos asking-price intelligence",
        "release_id": manifest["release_id"],
        "as_of": manifest["as_of"],
        "created_at": manifest["created_at"],
        "source_capture_fetched_at": manifest["source_capture_fetched_at"],
        "attribution": manifest["attribution"],
        "source_url": manifest["source_url"],
        "license_url": manifest["license_url"],
        "metric_definition": manifest["metric_definition"],
        "quality": manifest["quality"],
        "files": manifest["files"],
    }


@app.get("/api/geo/lagos-lgas")
def lagos_lgas():
    if not DEFAULT_DB.is_file():
        raise HTTPException(status_code=503, detail="Boundary dataset unavailable")
    with connect(DEFAULT_DB) as connection:
        collection = lagos_feature_collection(connection, 2)
    if len(collection["features"]) != 20:
        raise HTTPException(status_code=503, detail="Boundary dataset incomplete")
    return collection


@app.get("/api/preview")
def preview(segment: str = Query(default="all_residential"),
            bedrooms: str = Query(default="all"), area: str = Query(default="")):
    if segment not in {"all_residential", "flats_apartments", "houses"}:
        raise HTTPException(status_code=422, detail="Unknown segment")
    if bedrooms != "all":
        raise HTTPException(status_code=422, detail="Bedroom-level locality statistics are unavailable from this source")
    folder, manifest = current_release()
    name = "areas.csv" if segment == "all_residential" and bedrooms == "all" else "segments.csv"
    path = verified_file(folder, manifest, name)
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if name == "segments.csv":
        rows = [row for row in rows if row["segment"] == segment and
                (row["bedrooms"] or "all") == bedrooms]
    if area:
        rows = [row for row in rows if area.casefold() in row["area"].casefold()]
    rows.sort(key=lambda row: row["area"].casefold())
    return {"release_id": manifest["release_id"], "rows": rows,
            "count": len(rows), "dataset_file": name}


@app.get("/download/view.csv")
def download_view(segment: str = Query(default="all_residential"),
                  bedrooms: str = Query(default="all"), area: str = Query(default="")):
    result = preview(segment, bedrooms, area)
    folder, manifest = current_release()
    path = verified_file(folder, manifest, result["dataset_file"])
    with path.open(newline="", encoding="utf-8") as handle:
        fields = csv.DictReader(handle).fieldnames
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(result["rows"])
    return Response(
        content=buffer.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="lagos_market_{result["release_id"]}_selection.csv"'},
    )


@app.get("/download/{name}")
def download(name: str):
    folder, manifest = current_release()
    path = verified_file(folder, manifest, name)
    media_type = "application/vnd.apache.parquet" if name.endswith(".parquet") else "text/csv"
    return FileResponse(path, media_type=media_type, filename=f"lagos_{manifest['release_id']}_{name}")
