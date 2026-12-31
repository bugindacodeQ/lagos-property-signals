# Market data portal

The public market site is live at https://bugindacodeq.github.io/lagos-property-signals/.
It serves real, versioned Nigeria Property Centre asking-price statistics for Lagos.
Area data can be filtered by property type and locality. CSV downloads follow the
selected view; Parquet contains the full table. Bedroom-level citywide monthly
figures are in the separate segment_monthly dataset. Bedroom-level locality
statistics are unavailable from this source.

The site uses the requested Regrid Data Store and Dribbble reference for layout
direction. No artwork from either reference is copied. Source attribution and the
CC BY 4.0 license link appear in the footer. It does not offer listing records,
transaction prices, or contact data.

## Automation

The GitHub Actions workflow checks code and tries a daily market refresh at
08:15 Lagos time. NPC returned HTTP 403 to the first GitHub-hosted crawler.
When collection fails, GitHub Pages redeploys the last verified release.

The Windows script `scripts/refresh-market.ps1` collects from the machine that
successfully reached NPC. It uses `.tmp/automation-repo` as an isolated clone,
uses the project's installed `.venv` with the API and Parquet extras, retains
capture history, checks quality, and pushes release files. A data-only
push triggers Pages deployment. Run the script once manually, then schedule it
daily at 08:15 local time. The computer must be on with GitHub credentials
available. Logs are written to `.tmp/market-refresh.log`. If NPC denies this
machine, stop collection and use a licensed feed.

## Local preview and operator dashboard

Run the local portal from the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn dashboard.portal:app --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001. For the internal operator dashboard, install
`.[dashboard]` and run `python -m streamlit run dashboard/app.py`. The operator
view reads the local warehouse. Its listing views require an actual licensed
feed and are not a public customer product.
