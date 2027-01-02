"""Point-in-time listing features derived only from observed feed history."""

import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from statistics import median

from property_signals.features.history import listing_history


def is_stale(last_seen_at: str, as_of: datetime) -> bool:
    """A listing unseen for more than seven days is no longer fresh."""
    return (as_of - datetime.fromisoformat(last_seen_at).astimezone(timezone.utc)).total_seconds() > 7 * 86400


def listing_signals(connection: sqlite3.Connection, source_id: str, as_of: str | None = None) -> list[dict]:
    """Return one row per listing using observations and sightings known by as_of."""
    parsed_cutoff = datetime.fromisoformat(as_of) if as_of else datetime.now(timezone.utc)
    if parsed_cutoff.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    cutoff = parsed_cutoff.astimezone(timezone.utc).isoformat()
    observations = [
        (row["source_record_id"], row["observed_at"], row["row_sha256"],
         row["status"], row["asking_price_ngn"], row["area"],
         row["property_type"], row["beds"], row["latitude"], row["longitude"])
        for row in listing_history(connection, source_id, cutoff)
    ]
    # Older warehouses may have sightings recorded before row hashes were added.
    if not observations:
        observations = connection.execute(
            """SELECT source_record_id, observed_at, row_sha256, status,
                      asking_price_ngn, area, property_type, beds, latitude, longitude
               FROM listing_observations WHERE source_id = ? AND observed_at <= ?
               ORDER BY source_record_id, observed_at, row_sha256""",
            (source_id, cutoff),
        ).fetchall()
    sightings = dict(
        (row[0], (row[1], row[2])) for row in connection.execute(
            """SELECT source_record_id, MIN(observed_at), MAX(observed_at)
               FROM listing_sightings WHERE source_id = ? AND observed_at <= ?
               GROUP BY source_record_id""",
            (source_id, cutoff),
        )
    )
    grouped = defaultdict(list)
    for row in observations:
        grouped[row[0]].append(row)
    active_groups = defaultdict(list)
    for listing_id, versions in grouped.items():
        last = versions[-1]
        last_seen = sightings.get(listing_id, (versions[0][1], last[1]))[1]
        fresh = not is_stale(last_seen, parsed_cutoff)
        if last[3].lower() == "active" and fresh:
            active_groups[(last[5].strip().casefold(), last[6].strip().casefold(), last[7])].append(last[4])
    result = []
    for listing_id, versions in grouped.items():
        last = versions[-1]
        first_seen, last_seen = sightings.get(listing_id, (versions[0][1], last[1]))
        stale = is_stale(last_seen, parsed_cutoff)
        first_price = versions[0][4]
        price = last[4]
        comparable_prices = active_groups.get(
            (last[5].strip().casefold(), last[6].strip().casefold(), last[7]), []
        )
        peers = comparable_prices.copy()
        if last[3].lower() == "active" and not stale:
            peers.remove(price)
        peer_median = int(median(peers)) if len(peers) >= 5 else None
        days_observed = max(0, (datetime.fromisoformat(last_seen) - datetime.fromisoformat(first_seen)).days)
        result.append({
            "source_id": source_id, "source_record_id": listing_id,
            "as_of": cutoff, "status": last[3], "asking_price_ngn": price,
            "area": last[5], "property_type": last[6], "beds": last[7],
            "first_seen_at": first_seen, "last_seen_at": last_seen,
            "is_stale": stale,
            "days_observed": days_observed,
            "price_change_count": sum(a[4] != b[4] for a, b in zip(versions, versions[1:])),
            "price_change_pct": round((price / first_price - 1) * 100, 2) if first_price else None,
            "comparable_count": len(peers), "comparable_median_asking_ngn": peer_median,
            "below_comparable_median_pct": round((1 - price / peer_median) * 100, 2) if peer_median else None,
            "coordinate_precision": "source_point" if last[8] is not None and last[9] is not None else "unknown",
        })
    return sorted(result, key=lambda row: row["source_record_id"])
