"""Extract licensed Lagos area statistics from NPC's market-data page."""

import re
from urllib.parse import urlsplit
from bs4 import BeautifulSoup


def supported_lagos_sale_url(url: str) -> bool:
    path = urlsplit(url).path.rstrip("/")
    return path in {
        "/market-trends/average-prices/for-sale/lagos",
        "/market-trends/average-prices/for-sale/flats-apartments/lagos",
        "/market-trends/average-prices/for-sale/houses/lagos",
    }


def naira_amount(value: str) -> int:
    cleaned = value.replace("₦", "").replace(",", "").strip()
    match = re.fullmatch(r"([\d.]+)\s*([KMB])?", cleaned, re.I)
    if not match:
        raise ValueError(f"Cannot parse naira amount: {value!r}")
    multiplier = {None: 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
    return round(float(match.group(1)) * multiplier[match.group(2).upper() if match.group(2) else None])


def parse_area_stats(html: bytes) -> tuple[str, list[dict], int]:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading is None or "Lagos" not in heading.get_text(" ", strip=True):
        raise ValueError("Not a Lagos market-data page")
    page_text = soup.get_text(" ", strip=True)
    release = re.search(r"([A-Z][a-z]+ 20\d{2}) release", page_text)
    if release is None:
        raise ValueError("Market release month not found")
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        headers = [cell.get_text(" ", strip=True) for cell in rows[0].find_all(["th", "td"], recursive=False)]
        if headers[:2] != ["Locality", "Figure"]:
            continue
        if not {"Typical range", "On last month", "Listings"}.issubset(headers):
            continue
        figure_col = headers.index("Figure")
        range_col = headers.index("Typical range")
        change_col = headers.index("On last month")
        count_col = headers.index("Listings")
        records = []
        suppressed = 0
        for row in rows[1:]:
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
            if len(cells) <= max(figure_col, range_col, change_col, count_col) or not cells[0] or not cells[figure_col]:
                continue
            if cells[figure_col] == "—":
                suppressed += 1
                continue
            bounds = re.split(r"\s*[–-]\s*", cells[range_col])
            low = naira_amount(bounds[0]) if len(bounds) == 2 else None
            high = naira_amount(bounds[1]) if len(bounds) == 2 else None
            change = re.search(r"[−-]?\d+(?:\.\d+)?", cells[change_col])
            records.append({
                "area": cells[0],
                "median_asking_ngn": naira_amount(cells[figure_col]),
                "typical_low_ngn": low,
                "typical_high_ngn": high,
                "month_change_pct": float(change.group().replace("−", "-")) if change else None,
                "listing_count": int(cells[count_col].replace(",", "")) if cells[count_col] else None,
            })
        if not records:
            raise ValueError("No locality statistics found")
        return release.group(1), records, suppressed
    raise ValueError("Locality statistics table not found")


def parse_monthly_market_stats(html: bytes) -> list[dict]:
    """Parse only the current-method monthly rows; older methods are incomparable."""
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        headers = [cell.get_text(" ", strip=True) for cell in rows[0].find_all(["th", "td"], recursive=False)]
        if headers[:2] != ["Month", "Figure"] or not {
            "Typical range", "Listings", "On last month", "Released", "Notes"
        }.issubset(headers):
            continue
        figure_col = headers.index("Figure")
        range_col = headers.index("Typical range")
        count_col = headers.index("Listings")
        change_col = headers.index("On last month")
        released_col = headers.index("Released")
        notes_col = headers.index("Notes")
        records = []
        for row in rows[1:]:
            cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
            if cells and cells[0].startswith("Method changed"):
                break
            if len(cells) <= max(figure_col, range_col, count_col, change_col, released_col, notes_col):
                continue
            month = re.match(r"([A-Z][a-z]+ 20\d{2})", cells[0])
            if not month or not cells[figure_col].startswith("₦"):
                continue
            bounds = re.split(r"\s*[–-]\s*", cells[range_col])
            change = re.search(r"[−-]?\d+(?:\.\d+)?", cells[change_col])
            records.append({
                "release_month": month.group(1),
                "median_asking_ngn": naira_amount(cells[figure_col]),
                "typical_low_ngn": naira_amount(bounds[0]) if len(bounds) == 2 else None,
                "typical_high_ngn": naira_amount(bounds[1]) if len(bounds) == 2 else None,
                "listing_count": int(cells[count_col].replace(",", "")),
                "month_change_pct": float(change.group().replace("−", "-")) if change else None,
                "released_at": cells[released_col],
                "reconstructed": "Reconstructed" in cells[notes_col],
            })
        if not records:
            raise ValueError("No current-method monthly statistics found")
        return records
    raise ValueError("Monthly statistics table not found")
