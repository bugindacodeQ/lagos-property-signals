from pathlib import Path
from datetime import datetime, timezone

from property_signals.ingest.discovery import (
    allowed_url, discover_links, enqueue, exclude_out_of_scope, mark_result,
    next_pending, register_source, schedule_due,
)
from property_signals.storage import connect


def test_discovery_stays_inside_source_scope():
    base = "https://example.org/market/lagos"
    html = (
        b'<a href="/market/ikeja">Ikeja</a>'
        b'<a href="/listings/one">Listing</a>'
        b'<a href="https://other.example/market/lekki">Other</a>'
        b'<a href="/market/ikeja#prices">Duplicate</a>'
    )
    assert discover_links(html, base, ["https://example.org/market"]) == [
        "https://example.org/market/ikeja"
    ]
    assert allowed_url("https://example.org/market/lagos?bedrooms=2",
                       ["https://example.org/market/lagos"])
    assert not allowed_url("https://example.org/market/lagos-other",
                           ["https://example.org/market/lagos"])
    assert not allowed_url("https://example.org/market/lagos/ikeja",
                           ["https://example.org/market/lagos"], exact_paths=True)


def test_source_queue_persists_status():
    config = {
        "source_id": "market",
        "name": "Market",
        "source_type": "market_data",
        "seed_urls": ["https://example.org/market/lagos"],
        "allowed_url_prefixes": ["https://example.org/market"],
    }
    with connect(Path(":memory:")) as connection:
        register_source(connection, config)
        assert next_pending(connection, "market") == config["seed_urls"][0]
        mark_result(connection, "market", config["seed_urls"][0])
        register_source(connection, config)
        assert next_pending(connection, "market") is None
        assert schedule_due(connection, "market", 24) == 1
        assert next_pending(connection, "market") == config["seed_urls"][0]


def test_recent_capture_is_not_due():
    config = {
        "source_id": "market", "name": "Market", "source_type": "market_data",
        "seed_urls": ["https://example.org/market/lagos"],
        "allowed_url_prefixes": ["https://example.org/market"],
    }
    with connect(Path(":memory:")) as connection:
        register_source(connection, config)
        connection.execute(
            """INSERT INTO captures
               (source_url, fetched_at, status_code, content_sha256, byte_count, local_path, source_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (config["seed_urls"][0], datetime.now(timezone.utc).isoformat(),
             200, "hash", 1, "object", "market"),
        )
        mark_result(connection, "market", config["seed_urls"][0])
        assert schedule_due(connection, "market", 24) == 0
        assert next_pending(connection, "market") is None


def test_existing_queue_is_pruned_when_scope_narrows():
    config = {
        "source_id": "market", "name": "Market", "source_type": "market_data",
        "seed_urls": ["https://example.org/market/lagos"],
        "allowed_url_prefixes": ["https://example.org/market/lagos"],
    }
    with connect(Path(":memory:")) as connection:
        register_source(connection, config)
        enqueue(connection, "market", "https://example.org/market/lagos/ikeja", None)
        assert exclude_out_of_scope(connection, "market", config["allowed_url_prefixes"],
                                    exact_paths=True) == 1
        assert next_pending(connection, "market") == config["seed_urls"][0]
