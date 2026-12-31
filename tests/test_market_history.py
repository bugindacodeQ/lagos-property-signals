from property_signals.clean.npc_market import parse_area_stats, parse_monthly_market_stats


def test_monthly_parser_stops_at_method_change():
    html = """<table><tr><th>Month</th><th>Figure</th><th>Typical range</th>
      <th>Listings</th><th>On last month</th><th>On a year ago</th>
      <th>Released</th><th>Notes</th><th>Link</th></tr>
      <tr><td>November 2026 Latest</td><td>₦320.1M</td>
      <td>₦172.5M–₦617.9M</td><td>57,682</td><td>▼ −0.3%</td>
      <td>Not available</td><td>11 Dec 2026</td><td>—</td><td>Link</td></tr>
      <tr><td>Method changed, September 2026. Earlier rows are incomparable.</td></tr>
      <tr><td>August 2026</td><td>₦428M</td><td>Not published</td>
      <td>0</td><td>Not comparable</td><td>Not available</td><td>1 Sep 2026</td>
      <td>Previous method</td><td>Link</td></tr></table>"""
    rows = parse_monthly_market_stats(html.encode("utf-8"))
    assert len(rows) == 1
    assert rows[0]["median_asking_ngn"] == 320_100_000
    assert rows[0]["month_change_pct"] == -0.3


def test_gross_yield_column_does_not_shift_locality_fields():
    html = """<h1>Flat prices in Lagos</h1><p>November 2026 release</p>
      <table><tr><th>Locality</th><th>Figure</th><th>Gross yield</th>
      <th>Typical range</th><th>On last month</th><th>Listings</th></tr>
      <tr><td>Lekki</td><td>₦222.1M</td><td>4.2%</td>
      <td>₦146.5M–₦322M</td><td>▲ +0.9%</td><td>7,643</td></tr></table>"""
    month, rows, suppressed = parse_area_stats(html.encode("utf-8"))
    assert month == "November 2026"
    assert suppressed == 0
    assert rows[0]["listing_count"] == 7643
    assert rows[0]["month_change_pct"] == 0.9
