"""Customer API key and source entitlement management."""

import hashlib
import secrets
import sqlite3
from datetime import datetime, timezone


def create_client(connection: sqlite3.Connection, client_id: str) -> str:
    if not client_id.strip():
        raise ValueError("client_id must not be blank")
    token = secrets.token_urlsafe(32)
    connection.execute(
        "INSERT INTO api_clients VALUES (?, ?, 1, ?)",
        (client_id, hashlib.sha256(token.encode()).hexdigest(),
         datetime.now(timezone.utc).isoformat()),
    )
    connection.commit()
    return token


def grant_client_source(connection: sqlite3.Connection, client_id: str, source_id: str) -> None:
    if not source_id.strip():
        raise ValueError("source_id must not be blank")
    connection.execute(
        "INSERT INTO api_client_sources(client_id, source_id) VALUES (?, ?)",
        (client_id, source_id),
    )
    connection.commit()


def revoke_client(connection: sqlite3.Connection, client_id: str) -> None:
    cursor = connection.execute(
        "UPDATE api_clients SET active = 0 WHERE client_id = ?", (client_id,),
    )
    if cursor.rowcount == 0:
        raise ValueError(f"Unknown client: {client_id}")
    connection.commit()


def authenticate_client(connection: sqlite3.Connection, token: str | None) -> str | None:
    if not token:
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    row = connection.execute(
        "SELECT client_id FROM api_clients WHERE key_sha256 = ? AND active = 1",
        (digest,),
    ).fetchone()
    return row[0] if row else None


def client_has_source(connection: sqlite3.Connection, client_id: str, source_id: str) -> bool:
    return connection.execute(
        """SELECT 1 FROM api_client_sources
           WHERE client_id = ? AND source_id = ?""",
        (client_id, source_id),
    ).fetchone() is not None
