"""Read-only integration check against a copy of the real local warehouse."""

import sqlite3
from contextlib import contextmanager

from fastapi.testclient import TestClient

import property_signals.api as api
from property_signals.clients import create_client, grant_client_source
from property_signals.config import DEFAULT_DB


def main() -> None:
    if not DEFAULT_DB.is_file():
        raise SystemExit(f"Warehouse not found: {DEFAULT_DB}")
    source = sqlite3.connect(DEFAULT_DB)
    copy = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        source.backup(copy)
        token = create_client(copy, "smoke_check")
        grant_client_source(copy, "smoke_check", "npc_market")

        @contextmanager
        def copied_warehouse():
            yield copy

        api.warehouse = copied_warehouse
        client = TestClient(api.app)
        headers = {"X-API-Key": token}
        counts = {}
        for path in ("/v1/market/areas", "/v1/market/monthly",
                     "/v1/market/segments"):
            response = client.get(path, headers=headers)
            response.raise_for_status()
            counts[path] = len(response.json()["items"])
        print(counts)
        if not counts["/v1/market/areas"] or not counts["/v1/market/segments"]:
            raise SystemExit("Market API returned an empty release")
    finally:
        source.close()
        copy.close()


if __name__ == "__main__":
    main()
