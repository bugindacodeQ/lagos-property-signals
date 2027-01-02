"""Signed partner push intake. Deploy separately from the customer read API."""

import hashlib
import hmac
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request

from property_signals.config import DATA_DIR, DEFAULT_DB
from property_signals.ingest.partner_feed import import_partner_bytes
from property_signals.publish import publish_listings
from property_signals.storage import connect

MAX_BODY = 20 * 1024 * 1024
app = FastAPI(title="Property Signals Partner Intake")


@app.post("/v1/ingest/{source_id}/listing-snapshot")
async def listing_snapshot(source_id: str, request: Request,
                           x_feed_signature: str | None = Header(default=None),
                           x_feed_timestamp: str | None = Header(default=None)) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", source_id):
        raise HTTPException(status_code=400, detail="Invalid source ID")
    secret = os.environ.get(f"PROPERTY_SIGNALS_WEBHOOK_SECRET_{source_id.upper()}")
    if not secret:
        raise HTTPException(status_code=503, detail="Source intake is not configured")
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "text/csv":
        raise HTTPException(status_code=415, detail="Expected text/csv")
    try:
        sent_at = datetime.fromisoformat(x_feed_timestamp or "")
        if sent_at.tzinfo is None or abs((datetime.now(timezone.utc) - sent_at).total_seconds()) > 300:
            raise ValueError("Timestamp outside five-minute window")
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid feed timestamp") from exc
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY:
            raise HTTPException(status_code=413, detail="Feed exceeds 20 MiB")
    signed_bytes = x_feed_timestamp.encode("utf-8") + b"\n" + body
    expected = "sha256=" + hmac.new(secret.encode(), signed_bytes, hashlib.sha256).hexdigest()
    if not x_feed_signature or not hmac.compare_digest(expected, x_feed_signature):
        raise HTTPException(status_code=401, detail="Invalid feed signature")
    try:
        with connect(DEFAULT_DB) as connection:
            total, inserted = import_partner_bytes(
                connection, source_id=source_id, body=bytes(body),
                raw_dir=DATA_DIR / "raw", source_url=f"partner-push://{source_id}/listing-snapshot",
                s3_bucket=os.environ.get("PROPERTY_SIGNALS_S3_BUCKET"),
            )
            release = publish_listings(
                connection, source_id, DATA_DIR / "releases",
                parquet=True, s3_bucket=os.environ.get("PROPERTY_SIGNALS_S3_BUCKET"),
            )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"source_id": source_id, "received_rows": total,
            "new_observations": inserted, "release_id": release.name}
