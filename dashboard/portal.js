const $ = (id) => document.getElementById(id);
const money = (value) => value === '' || value == null ? '—' : '₦' + Number(value).toLocaleString('en-NG');
const count = (value) => value === '' || value == null ? '—' : Number(value).toLocaleString('en-NG');
let catalog = null;
let activeFile = 'areas.csv';
let requestNumber = 0;

function setNotice(message, error = false) {
  $('notice').textContent = message;
  $('notice').classList.toggle('error', error);
}

function updateDownloads() {
  const base = activeFile.replace('.csv', '');
  const query = new URLSearchParams({segment: $('segment').value, bedrooms: $('bedrooms').value, area: $('area').value.trim()});
  $('csv-link').href = catalog ? `/download/view.csv?${query}` : '#';
  const name = `${base}.parquet`;
  const available = Boolean(catalog?.files[name]);
  $('parquet-link').href = available ? `/download/${name}` : '#';
  for (const link of [$('csv-link'), $('parquet-link')]) {
    link.classList.toggle('disabled', !catalog || (link.id === 'parquet-link' && !available));
    link.setAttribute('aria-disabled', String(!catalog || (link.id === 'parquet-link' && !available)));
  }
}

function renderRows(rows) {
  const body = $('results-body');
  body.replaceChildren();
  if (!rows.length) {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 5;
    td.className = 'empty';
    td.textContent = 'No localities match these filters.';
    tr.append(td);
    body.append(tr);
    return;
  }
  for (const row of rows) {
    const tr = document.createElement('tr');
    const change = row.month_change_pct === '' ? null : Number(row.month_change_pct);
    const values = [row.area, money(row.median_asking_ngn),
      `${money(row.typical_low_ngn)} – ${money(row.typical_high_ngn)}`,
      count(row.listing_count), change === null ? '—' : `${change > 0 ? '+' : ''}${change.toFixed(1)}%`];
    values.forEach((value, index) => {
      const td = document.createElement('td');
      td.textContent = value;
      if (index === 4) td.className = `change ${change === null || change === 0 ? 'flat' : change > 0 ? 'up' : 'down'}`;
      tr.append(td);
    });
    body.append(tr);
  }
}

async function loadPreview() {
  const serial = ++requestNumber;
  const segment = $('segment').value;
  const bedrooms = $('bedrooms').value;
  const area = $('area').value.trim();
  const query = new URLSearchParams({segment, bedrooms, area});
  try {
    const response = await fetch(`/api/preview?${query}`);
    if (!response.ok) throw new Error((await response.json()).detail || 'Could not load dataset preview');
    const data = await response.json();
    if (serial !== requestNumber) return;
    activeFile = data.dataset_file;
    $('row-count').textContent = `${data.count.toLocaleString('en-NG')} rows`;
    $('result-subtitle').textContent = `${segment === 'all_residential' ? 'All residential' : segment === 'houses' ? 'Houses' : 'Flats & apartments'} · ${bedrooms === 'all' ? 'all bedrooms' : `${bedrooms} bedroom${bedrooms === '1' ? '' : 's'}`}`;
    renderRows(data.rows);
    updateDownloads();
  } catch (error) {
    setNotice(error.message, true);
    renderRows([]);
  }
}

async function start() {
  try {
    const response = await fetch('/api/catalog');
    if (!response.ok) throw new Error((await response.json()).detail || 'Could not load the release');
    catalog = await response.json();
    $('area-count').textContent = count(catalog.quality.area_rows);
    $('segment-count').textContent = count(catalog.quality.segment_area_rows);
    $('period').textContent = catalog.as_of;
    $('release-id').textContent = catalog.release_id;
    $('release-id').title = catalog.release_id;
    $('source-period').textContent = `Source period: ${catalog.as_of}`;
    $('provenance').textContent = `Source: ${catalog.attribution}`;
    $('source-link').href = catalog.source_url;
    $('license-link').href = catalog.license_url;
    setNotice(`Published release ${catalog.release_id} · ${catalog.metric_definition}`);
    await loadPreview();
  } catch (error) {
    setNotice(error.message, true);
    $('results-body').innerHTML = '<tr><td colspan="5" class="empty">No published market release is available yet.</td></tr>';
    updateDownloads();
  }
}

let searchTimer;
$('segment').addEventListener('change', () => { if ($('segment').value === 'all_residential') $('bedrooms').value = 'all'; $('bedrooms').disabled = $('segment').value === 'all_residential'; loadPreview(); });
$('bedrooms').addEventListener('change', loadPreview);
$('area').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadPreview, 180); });
$('reset').addEventListener('click', () => { $('segment').value = 'all_residential'; $('bedrooms').value = 'all'; $('bedrooms').disabled = true; $('area').value = ''; loadPreview(); });
$('bedrooms').disabled = true;
start();
