"""Source-scoped URL discovery with a persistent crawl queue."""

import json
import sqlite3
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def allowed_url(url: str, prefixes: list[str], *, exact_paths: bool = False) -> bool:
    parsed = urlparse(url)
    if exact_paths:
        return parsed.scheme in {"http", "https"} and any(
            parsed.scheme == urlparse(prefix).scheme and
            parsed.netloc == urlparse(prefix).netloc and
            parsed.path.rstrip("/") == urlparse(prefix).path.rstrip("/")
            for prefix in prefixes
        )
    return parsed.scheme in {"http", "https"} and any(
        url == prefix or url.startswith(prefix.rstrip("/") + "/") or
        url.startswith(prefix.rstrip("/") + "?")
        for prefix in prefixes
    )


def discover_links(html: bytes, base_url: str, prefixes: list[str], *,
                   exact_paths: bool = False) -> list[str]:
    parser = _LinkParser()
    parser.feed(html.decode("utf-8", errors="replace"))
    urls = set()
    for href in parser.hrefs:
        url = urldefrag(urljoin(base_url, href)).url
        if allowed_url(url, prefixes, exact_paths=exact_paths):
            urls.add(url)
    return sorted(urls)


def register_source(connection: sqlite3.Connection, config: dict) -> None:
    required = {"source_id", "name", "source_type", "seed_urls", "allowed_url_prefixes"}
    missing = required - config.keys()
    if missing:
        raise ValueError(f"Source config missing: {', '.join(sorted(missing))}")
    if not config["allowed_url_prefixes"]:
        raise ValueError("Source must have at least one allowed URL prefix")
    for url in config["seed_urls"]:
        if not allowed_url(url, config["allowed_url_prefixes"],
                           exact_paths=config.get("exact_paths", False)):
            raise ValueError(f"Seed URL is outside source scope: {url}")
    connection.execute(
        """INSERT INTO sources(source_id, name, source_type, config_json)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(source_id) DO UPDATE SET
           name=excluded.name, source_type=excluded.source_type,
           config_json=excluded.config_json""",
        (config["source_id"], config["name"], config["source_type"],
         json.dumps(config, sort_keys=True)),
    )
    for url in config["seed_urls"]:
        enqueue(connection, config["source_id"], url, None)
    connection.commit()


def enqueue(
    connection: sqlite3.Connection, source_id: str, url: str, discovered_from: str | None
) -> bool:
    cursor = connection.execute(
        """INSERT OR IGNORE INTO discovery_queue
           (source_id, url, discovered_from, discovered_at)
           VALUES (?, ?, ?, ?)""",
        (source_id, url, discovered_from, datetime.now(timezone.utc).isoformat()),
    )
    return cursor.rowcount > 0


def next_pending(connection: sqlite3.Connection, source_id: str) -> str | None:
    row = connection.execute(
        """SELECT url FROM discovery_queue
           WHERE source_id = ? AND status = 'pending'
           ORDER BY CASE WHEN discovered_from IS NULL THEN 0 ELSE 1 END,
                    discovered_at, url LIMIT 1""",
        (source_id,),
    ).fetchone()
    return row[0] if row else None


def exclude_out_of_scope(connection: sqlite3.Connection, source_id: str,
                         prefixes: list[str], *, exact_paths: bool = False) -> int:
    urls = [row[0] for row in connection.execute(
        "SELECT url FROM discovery_queue WHERE source_id = ? AND status = 'pending'",
        (source_id,),
    )]
    excluded = [url for url in urls if not allowed_url(url, prefixes, exact_paths=exact_paths)]
    connection.executemany(
        """UPDATE discovery_queue SET status = 'excluded'
           WHERE source_id = ? AND url = ?""",
        [(source_id, url) for url in excluded],
    )
    connection.commit()
    return len(excluded)


def retry_failed(connection: sqlite3.Connection, source_id: str) -> int:
    cursor = connection.execute(
        """UPDATE discovery_queue SET status = 'pending', last_error = NULL
           WHERE source_id = ? AND status = 'failed'""",
        (source_id,),
    )
    connection.commit()
    return cursor.rowcount


def schedule_due(connection: sqlite3.Connection, source_id: str, refresh_hours: float) -> int:
    """Requeue fetched pages whose last successful capture is older than the target."""
    if refresh_hours <= 0:
        raise ValueError("refresh_hours must be positive")
    threshold = datetime.now(timezone.utc).timestamp() - refresh_hours * 3600
    rows = connection.execute(
        """SELECT q.url, MAX(c.fetched_at)
           FROM discovery_queue q LEFT JOIN captures c
           ON c.source_id = q.source_id AND c.source_url = q.url
           WHERE q.source_id = ? AND q.status = 'fetched'
           GROUP BY q.url""",
        (source_id,),
    ).fetchall()
    due = [url for url, last_fetch in rows if last_fetch is None or
           datetime.fromisoformat(last_fetch).timestamp() <= threshold]
    connection.executemany(
        "UPDATE discovery_queue SET status = 'pending' WHERE source_id = ? AND url = ?",
        [(source_id, url) for url in due],
    )
    connection.commit()
    return len(due)


def mark_result(
    connection: sqlite3.Connection, source_id: str, url: str, error: str | None = None
) -> None:
    connection.execute(
        """UPDATE discovery_queue SET status = ?, last_error = ?
           WHERE source_id = ? AND url = ?""",
        ("failed" if error else "fetched", error, source_id, url),
    )
    connection.commit()
