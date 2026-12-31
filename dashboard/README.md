# Market data portal

The customer-facing market data portal combines a dataset selection and download
flow with a compact property dashboard layout. It reads the latest published,
versioned Lagos market release. The preview, row counts, and downloads come from
real release files; CSV exports apply the selected filters. Parquet downloads
contain the complete selected dataset. Downloads verify SHA-256 before serving.

Run from the repository root after installing the API extra:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[api]"
.\.venv\Scripts\python.exe -m uvicorn dashboard.portal:app --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001`. Run `property-signals publish-market --parquet`
first if no release exists. This local portal only serves the published NPC
market statistics. It does not show listing records, sell data, or accept payment.
Its layout direction uses the user-selected [Regrid Data Store](https://regrid.com/data-store)
and [Landify screenshot](https://cdn.dribbble.com/userupload/44452117/file/4e23bdec98824fa893ea621cb0ca7c0e.jpg?resize=752x&vertical=center)
as references. No artwork from those references is included.

# Local operator dashboard

Install the package with dashboard dependencies and launch from the repository root:

```powershell
python -m pip install -e ".[dashboard]"
python -m streamlit run dashboard/app.py
```

The dashboard reads the local warehouse, shows licensed published market statistics,
and only displays listing feeds with a current redistribution grant. It is an
operator view; it does not provide customer authentication. Deploy the API with an
API key for customer access. Map coordinates are shown only when supplied by a
source and have not been independently verified.
