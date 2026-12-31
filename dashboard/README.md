# Dashboard

The interactive map will live here after we have cleaned coordinates and historical features. No dashboard dependencies are needed for the first ingestion milestone.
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
