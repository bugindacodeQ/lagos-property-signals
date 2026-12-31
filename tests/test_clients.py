from pathlib import Path
from contextlib import contextmanager
import sqlite3

from fastapi.testclient import TestClient

import property_signals.api as api

from property_signals.clients import (
    authenticate_client, client_has_source, create_client, grant_client_source,
    revoke_client,
)
from property_signals.storage import connect


def test_customer_key_is_scoped_and_revocable():
    with connect(Path(":memory:")) as connection:
        token = create_client(connection, "brokerage_1")
        assert authenticate_client(connection, token) == "brokerage_1"
        assert authenticate_client(connection, "wrong") is None
        assert not client_has_source(connection, "brokerage_1", "npc_market")
        grant_client_source(connection, "brokerage_1", "npc_market")
        assert client_has_source(connection, "brokerage_1", "npc_market")
        assert not client_has_source(connection, "brokerage_1", "another_source")
        revoke_client(connection, "brokerage_1")
        assert authenticate_client(connection, token) is None


def test_market_api_requires_customer_entitlement(monkeypatch):
    with connect(Path(":memory:")) as seeded:
        connection = sqlite3.connect(":memory:", check_same_thread=False)
        seeded.backup(connection)
    try:
        token = create_client(connection, "pilot")

        @contextmanager
        def in_memory_warehouse():
            yield connection

        monkeypatch.setattr(api, "warehouse", in_memory_warehouse)
        client = TestClient(api.app)
        assert client.get("/v1/market/areas").status_code == 401
        response = client.get("/v1/market/areas", headers={"X-API-Key": token})
        assert response.status_code == 403
        grant_client_source(connection, "pilot", "npc_market")
        response = client.get("/v1/market/areas", headers={"X-API-Key": token})
        assert response.status_code == 200
        assert response.json()["items"] == []
    finally:
        connection.close()
