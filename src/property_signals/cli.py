"""Command-line entry point for live raw capture."""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from property_signals.config import DATA_DIR, DEFAULT_DB
from property_signals.clients import create_client, grant_client_source, revoke_client
from property_signals.clean.npc_market import (
    parse_area_stats, parse_monthly_market_stats, supported_lagos_sale_url,
)
from property_signals.ingest.http import fetch
from property_signals.ingest.robots import robot_policy, require_robots_permission
from property_signals.ingest.discovery import (
    allowed_url, discover_links, enqueue, exclude_out_of_scope, mark_result,
    next_pending, register_source, retry_failed,
    schedule_due,
)
from property_signals.ingest.partner_feed import import_partner_csv, pull_partner_csv, record_rights
from property_signals.ingest.geoboundaries import refresh_boundaries
from property_signals.storage import connect, insert_market_areas, insert_market_months, latest_capture, store_capture
from property_signals.publish import publish_listings, publish_market
from property_signals.ops import health_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Lagos property signal pipeline")
    subcommands = parser.add_subparsers(dest="command", required=True)
    capture = subcommands.add_parser("capture-url", help="Fetch and retain a real source response")
    capture.add_argument("url")
    capture.add_argument("--db", type=Path, default=DEFAULT_DB)
    capture.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw")
    capture.add_argument("--s3-bucket")
    crawl = subcommands.add_parser("crawl-source", help="Capture scoped pages from a source config")
    crawl.add_argument("config", type=Path)
    crawl.add_argument("--max-pages", type=int, default=5)
    crawl.add_argument("--delay-seconds", type=float, default=2.0)
    crawl.add_argument("--db", type=Path, default=DEFAULT_DB)
    crawl.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw")
    crawl.add_argument("--s3-bucket")
    crawl.add_argument("--retry-failed", action="store_true")
    extract = subcommands.add_parser("extract-market", help="Parse the latest captured NPC market page")
    extract.add_argument("--db", type=Path, default=DEFAULT_DB)
    extract.add_argument("--max-age-hours", type=float)
    extract.add_argument("--all-captures", action="store_true",
                         help="Extract the latest captured Lagos market page for each segment")
    rights = subcommands.add_parser("record-rights", help="Record an operator-reviewed source grant")
    rights.add_argument("grant", type=Path)
    rights.add_argument("--db", type=Path, default=DEFAULT_DB)
    partner = subcommands.add_parser("import-partner-csv", help="Import a real granted listing feed")
    partner.add_argument("source_id")
    partner.add_argument("input", type=Path)
    partner.add_argument("--db", type=Path, default=DEFAULT_DB)
    partner.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw")
    partner.add_argument("--s3-bucket")
    remote_partner = subcommands.add_parser("pull-partner-csv", help="Poll a licensed HTTPS listing feed")
    remote_partner.add_argument("config", type=Path)
    remote_partner.add_argument("--db", type=Path, default=DEFAULT_DB)
    remote_partner.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw")
    remote_partner.add_argument("--s3-bucket")
    market_release = subcommands.add_parser("publish-market", help="Build a versioned market-data release")
    market_release.add_argument("--output-root", type=Path, default=DATA_DIR / "releases")
    market_release.add_argument("--s3-bucket")
    market_release.add_argument("--parquet", action="store_true")
    market_release.add_argument("--db", type=Path, default=DEFAULT_DB)
    listing_release = subcommands.add_parser("publish-listings", help="Build a versioned listing release")
    listing_release.add_argument("source_id")
    listing_release.add_argument("--for-training", action="store_true")
    listing_release.add_argument("--output-root", type=Path, default=DATA_DIR / "releases")
    listing_release.add_argument("--s3-bucket")
    listing_release.add_argument("--parquet", action="store_true")
    listing_release.add_argument("--db", type=Path, default=DEFAULT_DB)
    new_client = subcommands.add_parser("create-client", help="Issue one customer API key")
    new_client.add_argument("client_id")
    new_client.add_argument("--db", type=Path, default=DEFAULT_DB)
    grant_client = subcommands.add_parser("grant-client-source", help="Allow a customer to query one source")
    grant_client.add_argument("client_id")
    grant_client.add_argument("source_id")
    grant_client.add_argument("--db", type=Path, default=DEFAULT_DB)
    revoke = subcommands.add_parser("revoke-client", help="Disable a customer API key")
    revoke.add_argument("client_id")
    revoke.add_argument("--db", type=Path, default=DEFAULT_DB)
    health = subcommands.add_parser("health-check", help="Check freshness and product data gates")
    health.add_argument("--db", type=Path, default=DEFAULT_DB)
    health.add_argument("--max-market-age-hours", type=float, default=48)
    health.add_argument("--require-listings", action="store_true")
    boundaries = subcommands.add_parser("refresh-boundaries", help="Fetch versioned Lagos state and LGA GeoJSON")
    boundaries.add_argument("--db", type=Path, default=DEFAULT_DB)
    boundaries.add_argument("--raw-dir", type=Path, default=DATA_DIR / "raw")
    boundaries.add_argument("--s3-bucket")
    args = parser.parse_args()

    if args.command == "refresh-boundaries":
        with connect(args.db) as connection:
            result = refresh_boundaries(connection, args.raw_dir, s3_bucket=args.s3_bucket)
        print(json.dumps(result, indent=2))
    elif args.command == "capture-url":
        status, content_type, body = fetch(args.url)
        with connect(args.db) as connection:
            result = store_capture(
                connection,
                raw_dir=args.raw_dir,
                source_url=args.url,
                status_code=status,
                content_type=content_type,
                body=body,
                s3_bucket=args.s3_bucket,
            )
        print(f"Captured {result['bytes']} bytes at {result['path']}")
        print(f"SHA-256: {result['sha256']}")
        if result["s3_uri"]:
            print(f"S3: {result['s3_uri']}")
    elif args.command == "crawl-source":
        if args.max_pages < 1 or args.delay_seconds < 0:
            parser.error("--max-pages must be positive and --delay-seconds nonnegative")
        config = json.loads(args.config.read_text(encoding="utf-8"))
        with connect(args.db) as connection:
            register_source(connection, config)
            policy = robot_policy(config["seed_urls"][0]) if config.get("robots_required") else None
            print(f"Excluded {exclude_out_of_scope(connection, config['source_id'], config['allowed_url_prefixes'], exact_paths=config.get('exact_paths', False))} out-of-scope queued URLs")
            print(f"Requeued {schedule_due(connection, config['source_id'], config.get('refresh_hours', 24))} due URLs")
            if args.retry_failed:
                print(f"Requeued {retry_failed(connection, config['source_id'])} failed URLs")
            failures = 0
            for index in range(args.max_pages):
                url = next_pending(connection, config["source_id"])
                if url is None:
                    break
                if not allowed_url(url, config["allowed_url_prefixes"],
                                   exact_paths=config.get("exact_paths", False)):
                    connection.execute(
                        """UPDATE discovery_queue SET status = 'excluded'
                           WHERE source_id = ? AND url = ?""",
                        (config["source_id"], url),
                    )
                    connection.commit()
                    print(f"EXCLUDED out-of-scope URL: {url}")
                    continue
                if index:
                    time.sleep(args.delay_seconds)
                try:
                    if policy is not None:
                        require_robots_permission(policy, url)
                    status, content_type, body = fetch(url)
                    result = store_capture(
                        connection, raw_dir=args.raw_dir, source_url=url,
                        status_code=status, content_type=content_type,
                        body=body, s3_bucket=args.s3_bucket,
                        source_id=config["source_id"],
                    )
                    new_urls = 0
                    if content_type and "html" in content_type.lower():
                        for found in discover_links(
                            body, url, config["allowed_url_prefixes"],
                            exact_paths=config.get("exact_paths", False),
                        ):
                            new_urls += enqueue(connection, config["source_id"], found, url)
                    mark_result(connection, config["source_id"], url)
                    print(f"OK {url} | {result['bytes']} bytes | {new_urls} new URLs")
                except Exception as exc:
                    failures += 1
                    mark_result(connection, config["source_id"], url, str(exc))
                    print(f"FAILED {url} | {exc}")
            if failures:
                raise SystemExit(f"{failures} source pages failed")
    elif args.command == "extract-market":
        with connect(args.db) as connection:
            source_url = "https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos"
            if args.all_captures:
                captures = connection.execute(
                    """SELECT c.source_url, c.content_sha256, c.local_path, c.fetched_at
                       FROM captures c JOIN (
                           SELECT source_url, MAX(id) AS id FROM captures
                           WHERE source_id = 'npc_market' GROUP BY source_url
                       ) latest ON c.id = latest.id
                       ORDER BY c.source_url"""
                ).fetchall()
                captures = [item for item in captures if supported_lagos_sale_url(item[0])]
            else:
                capture = latest_capture(connection, "npc_market", source_url)
                captures = [capture] if capture else []
            if not captures:
                parser.error("No npc_market capture found; run crawl-source first")
            for source_url, digest, local_path, fetched_at in captures:
                if args.max_age_hours is not None:
                    age_hours = (datetime.now(timezone.utc) - datetime.fromisoformat(fetched_at)).total_seconds() / 3600
                    if age_hours > args.max_age_hours:
                        parser.error(f"Capture is {age_hours:.1f} hours old: {source_url}")
                body = Path(local_path).read_bytes()
                release_month, records, suppressed = parse_area_stats(body)
                months = parse_monthly_market_stats(body)
                inserted = insert_market_areas(
                    connection, source_id="npc_market", source_url=source_url,
                    content_sha256=digest, release_month=release_month, records=records,
                )
                months_inserted = insert_market_months(
                    connection, source_id="npc_market", source_url=source_url,
                    content_sha256=digest, records=months,
                )
                print(
                    f"{source_url} | {release_month}: {len(records)} areas "
                    f"({suppressed} suppressed), {len(months)} months; "
                    f"inserted {inserted} areas and {months_inserted} months"
                )
    elif args.command == "record-rights":
        with connect(args.db) as connection:
            grant = record_rights(connection, args.grant)
        print(f"Recorded rights metadata for {grant['source_id']}; review evidence before delivery")
    elif args.command == "import-partner-csv":
        with connect(args.db) as connection:
            total, inserted = import_partner_csv(
                connection, source_id=args.source_id, path=args.input,
                raw_dir=args.raw_dir, s3_bucket=args.s3_bucket,
            )
        print(f"Read {total} partner listings; inserted {inserted} new observations")
    elif args.command == "pull-partner-csv":
        with connect(args.db) as connection:
            total, inserted = pull_partner_csv(
                connection, config_path=args.config, raw_dir=args.raw_dir,
                s3_bucket=args.s3_bucket,
            )
        print(f"Fetched {total} partner listings; inserted {inserted} new observations")
    elif args.command == "publish-market":
        with connect(args.db) as connection:
            release_dir = publish_market(
                connection, args.output_root, s3_bucket=args.s3_bucket,
                parquet=args.parquet,
            )
        print(f"Published market release: {release_dir}")
    elif args.command == "publish-listings":
        with connect(args.db) as connection:
            release_dir = publish_listings(
                connection, args.source_id, args.output_root,
                for_training=args.for_training, s3_bucket=args.s3_bucket,
                parquet=args.parquet,
            )
        print(f"Published listing release: {release_dir}")
    elif args.command == "create-client":
        with connect(args.db) as connection:
            token = create_client(connection, args.client_id)
        print(f"Client: {args.client_id}")
        print(f"API key (shown once): {token}")
    elif args.command == "grant-client-source":
        with connect(args.db) as connection:
            grant_client_source(connection, args.client_id, args.source_id)
        print(f"Granted {args.client_id} access to {args.source_id}")
    elif args.command == "revoke-client":
        with connect(args.db) as connection:
            revoke_client(connection, args.client_id)
        print(f"Revoked client: {args.client_id}")
    elif args.command == "health-check":
        with connect(args.db) as connection:
            report = health_report(connection, max_market_age_hours=args.max_market_age_hours)
        print(json.dumps(report, indent=2))
        if (args.require_listings and not report["listing_product_ready"]) or (
            not args.require_listings and not report["market_healthy"]
        ):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
