"""Build a public, static market-data site from a verified local release."""

import argparse
import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from dashboard.portal import APP_DIR, catalog, current_release, verified_file
from property_signals.config import DEFAULT_DB
from property_signals.ingest.geoboundaries import lagos_feature_collection
from property_signals.storage import connect


def build(output: Path) -> str:
    folder, manifest = current_release()
    quality = manifest.get("quality", {})
    if quality.get("area_rows", 0) < 20 or quality.get("segment_area_rows", 0) < 100:
        raise ValueError("Market release failed minimum coverage checks")
    with verified_file(folder, manifest, "segments.csv").open(newline="", encoding="utf-8") as handle:
        if any(row["bedrooms"] for row in csv.DictReader(handle)):
            raise ValueError("Bedroom-level locality rows are not supported by this source")
    fetched_at = manifest.get("source_capture_fetched_at")
    if not fetched_at or (datetime.now(timezone.utc) - datetime.fromisoformat(fetched_at)).total_seconds() > 48 * 3600:
        raise ValueError("Market release is more than 48 hours old")
    release_id = manifest["release_id"]
    output.mkdir(parents=True, exist_ok=True)
    data = output / "data"
    data.mkdir(exist_ok=True)
    archive = output / "releases" / release_id
    archive.mkdir(parents=True, exist_ok=True)

    html = (APP_DIR / "portal.html").read_text(encoding="utf-8")
    html = html.replace('href="/"', 'href="./"')
    html = html.replace('href="/portal.css"', 'href="./portal.css"')
    html = html.replace('src="/portal.js"',
                        'src="./portal.js"')
    html = html.replace('<script src="./portal.js" defer></script>',
                        '<script>window.PROPERTY_SIGNALS_STATIC = true;</script>\n'
                        '  <script src="./portal.js" defer></script>')
    (output / "index.html").write_text(html, encoding="utf-8")
    for name in ("portal.css", "portal.js"):
        shutil.copy2(APP_DIR / name, output / name)
    (output / ".nojekyll").touch()

    current_names = {"areas.csv", "areas.parquet", "monthly.csv", "monthly.parquet",
                     "segments.csv", "segments.parquet", "segment_monthly.csv",
                     "segment_monthly.parquet", "catalog.json", "areas.json", "segments.json",
                     "lagos-lgas.geojson"}
    for path in data.iterdir():
        if path.is_file() and path.name in current_names:
            path.unlink()

    for name in manifest["files"]:
        source = verified_file(folder, manifest, name)
        archived = archive / name
        if archived.is_file() and archived.read_bytes() != source.read_bytes():
            raise ValueError(f"Archived release changed: {archived}")
        shutil.copy2(source, archived)
        shutil.copy2(source, data / name)
    shutil.copy2(folder / "manifest.json", archive / "manifest.json")
    (data / "catalog.json").write_text(
        json.dumps(catalog(), ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    if DEFAULT_DB.is_file():
        with connect(DEFAULT_DB) as connection:
            boundaries = lagos_feature_collection(connection, 2)
        if len(boundaries["features"]) == 20:
            (data / "lagos-lgas.geojson").write_text(
                json.dumps(boundaries, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
    for name in ("areas", "segments"):
        with verified_file(folder, manifest, f"{name}.csv").open(
            newline="", encoding="utf-8"
        ) as handle:
            rows = list(csv.DictReader(handle))
        (data / f"{name}.json").write_text(
            json.dumps(rows, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
    return release_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("public"))
    args = parser.parse_args()
    print(f"Built public market site from release {build(args.output)}")


if __name__ == "__main__":
    main()
