import hashlib
import hmac
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from property_signals import ingest_webhook
from property_signals.storage import connect


def test_signed_partner_push_imports_and_publishes(tmp_path, monkeypatch):
    db = tmp_path / "warehouse.sqlite"
    with connect(db) as connection:
        connection.execute(
            "INSERT INTO source_rights VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("agency", "agreement", "digest", 1, 0, date.today().isoformat(), None, "now"),
        )
    monkeypatch.setattr(ingest_webhook, "DEFAULT_DB", db)
    monkeypatch.setattr(ingest_webhook, "DATA_DIR", tmp_path)
    monkeypatch.setenv("PROPERTY_SIGNALS_WEBHOOK_SECRET_AGENCY", "test-secret")
    releases = []
    monkeypatch.setattr(ingest_webhook, "publish_listings",
                        lambda *args, **kwargs: releases.append(args[1]) or Path("release-1"))
    body = b"source_record_id,status,asking_price_ngn,area,property_type\nA1,active,50000000,Ikeja,flat\n"
    client = TestClient(ingest_webhook.app)
    unsigned = client.post("/v1/ingest/agency/listing-snapshot", content=body,
                           headers={"content-type": "text/csv"})
    assert unsigned.status_code == 401
    with connect(db) as connection:
        assert connection.execute("SELECT COUNT(*) FROM captures").fetchone()[0] == 0
    timestamp = datetime.now(timezone.utc).isoformat()
    signature = "sha256=" + hmac.new(b"test-secret", timestamp.encode() + b"\n" + body,
                                     hashlib.sha256).hexdigest()
    response = client.post("/v1/ingest/agency/listing-snapshot", content=body,
                           headers={"content-type": "text/csv", "x-feed-signature": signature,
                                    "x-feed-timestamp": timestamp})
    assert response.status_code == 200
    assert response.json()["new_observations"] == 1
    assert releases == ["agency"]
