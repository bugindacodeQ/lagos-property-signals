"""Local operator dashboard for source coverage, market data, and permitted listings."""

import sqlite3
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import streamlit as st

from property_signals.config import DEFAULT_DB
from property_signals.features.listings import listing_signals
from property_signals.ingest.partner_feed import require_rights
from property_signals.storage import connect

st.set_page_config(page_title="Lagos Property Signals", layout="wide")
st.title("Lagos Property Signals")
st.caption("Advertised asking prices and observed feed history. No verified sale prices are included.")

if not DEFAULT_DB.is_file():
    st.warning("No warehouse found. Run the collection and extraction commands first.")
    st.stop()

with connect(DEFAULT_DB) as db:
    sources = [row[0] for row in db.execute(
        "SELECT DISTINCT source_id FROM listing_observations ORDER BY source_id")]
    permitted = []
    for source in sources:
        try:
            require_rights(db, source)
            permitted.append(source)
        except PermissionError:
            pass

    market_tab, listings_tab = st.tabs(["Market areas", "Listing signals"])
    with market_tab:
        head = db.execute(
            """SELECT content_sha256, release_month FROM market_area_observations
               WHERE source_id = 'npc_market' AND
                 source_url = 'https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos'
               ORDER BY parsed_at DESC LIMIT 1"""
        ).fetchone()
        if head:
            frame = pd.read_sql_query(
                """SELECT area, median_asking_ngn, listing_count, month_change_pct
                   FROM market_area_observations
                   WHERE source_id = 'npc_market' AND content_sha256 = ? AND
                     source_url = 'https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos'
                   ORDER BY area""",
                db, params=(head[0],),
            )
            st.markdown(
                f"Source: [Nigeria Property Centre House Price Index]"
                f"(https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos) "
                f"· [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) "
                f"· report period: {head[1]}"
            )
            st.dataframe(frame, use_container_width=True, hide_index=True)
            months = pd.read_sql_query(
                """SELECT release_month, median_asking_ngn, listing_count
                   FROM market_month_observations
                   WHERE source_id = 'npc_market' AND content_sha256 = ? AND
                     source_url = 'https://nigeriapropertycentre.com/market-trends/average-prices/for-sale/lagos'""",
                db, params=(head[0],),
            )
            if not months.empty:
                months["month"] = pd.to_datetime(months["release_month"], format="%B %Y")
                months = months.sort_values("month")
                st.subheader("Lagos monthly asking-price trend")
                st.line_chart(months.set_index("month")["median_asking_ngn"])
                st.caption("Only months under the current source methodology are compared.")
            segment_rows = pd.read_sql_query(
                """WITH latest AS (
                     SELECT source_url, MAX(id) AS id FROM captures
                     WHERE source_id = 'npc_market' GROUP BY source_url)
                   SELECT a.source_url, a.area, a.median_asking_ngn,
                          a.listing_count, a.month_change_pct
                   FROM market_area_observations a
                   JOIN latest l ON a.source_url = l.source_url
                   JOIN captures c ON c.id = l.id AND c.content_sha256 = a.content_sha256""",
                db,
            )
            if not segment_rows.empty:
                segment_rows["segment"] = segment_rows.source_url.map(
                    lambda url: "flats_apartments" if "/flats-apartments/" in urlsplit(url).path
                    else "houses" if "/houses/" in urlsplit(url).path else "all_residential"
                )
                segment_rows["bedrooms"] = segment_rows.source_url.map(
                    lambda url: parse_qs(urlsplit(url).query).get("bedrooms", ["all"])[0]
                )
                st.subheader("Market segments")
                segment_name = st.selectbox("Property segment", sorted(segment_rows.segment.unique()))
                available_beds = sorted(segment_rows[segment_rows.segment == segment_name].bedrooms.unique())
                bedroom_choice = st.selectbox("Bedrooms", available_beds)
                chosen = segment_rows[(segment_rows.segment == segment_name) &
                                      (segment_rows.bedrooms == bedroom_choice)]
                st.dataframe(chosen.drop(columns=["source_url", "segment", "bedrooms"]),
                             use_container_width=True, hide_index=True)
        else:
            st.info("No market observations have been extracted yet.")

    with listings_tab:
        if not permitted:
            st.info("No currently permitted listing feed is available.")
        else:
            source = st.selectbox("Source", permitted)
            signals = pd.DataFrame(listing_signals(db, source))
            if signals.empty:
                st.info("No listing observations are available for this source.")
            else:
                area = st.selectbox("Area", ["All", *sorted(signals.area.dropna().unique())])
                if area != "All":
                    signals = signals[signals.area == area]
                st.metric("Listings", len(signals))
                st.dataframe(signals, use_container_width=True, hide_index=True)
                ids = signals.source_record_id.tolist()
                if ids:
                    selected = st.selectbox("Listing history", ids)
                    history = pd.read_sql_query(
                        """SELECT observed_at, status, asking_price_ngn, area, property_type,
                                  beds, baths, latitude, longitude
                           FROM listing_observations
                           WHERE source_id = ? AND source_record_id = ?
                           ORDER BY observed_at""",
                        db, params=(source, selected),
                    )
                    st.dataframe(history, use_container_width=True, hide_index=True)
                points = pd.read_sql_query(
                    """SELECT latitude, longitude FROM listing_observations
                       WHERE source_id = ? AND latitude IS NOT NULL AND longitude IS NOT NULL""",
                    db, params=(source,),
                ).drop_duplicates()
                if not points.empty:
                    st.caption("Map points are coordinates supplied by the source; their accuracy has not been verified.")
                    st.map(points)
