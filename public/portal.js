const $ = (id) => document.getElementById(id);
const staticMode = Boolean(window.PROPERTY_SIGNALS_STATIC);
const money = (value) => value === '' || value == null ? '—' : '₦' + Number(value).toLocaleString('en-NG');
const count = (value) => value === '' || value == null ? '—' : Number(value).toLocaleString('en-NG');
let catalog = null;
let activeFile = 'areas.csv';
let requestNumber = 0;
let selectedRows = [];
let selectedFields = [];

function setNotice(message, error = false) {
  $('notice').textContent = message;
  $('notice').classList.toggle('error', error);
}

function updateDownloads() {
  const base = activeFile.replace('.csv', '');
  const query = new URLSearchParams({segment: $('segment').value, bedrooms: 'all', area: $('area').value.trim()});
  $('csv-link').href = staticMode ? '#' : catalog ? `/download/view.csv?${query}` : '#';
  const name = `${base}.parquet`;
  const available = Boolean(catalog?.files[name]);
  $('parquet-link').href = available ? (staticMode ? `./data/${name}` : `/download/${name}`) : '#';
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
  const bedrooms = 'all';
  const area = $('area').value.trim();
  const query = new URLSearchParams({segment, bedrooms, area});
  try {
    let data;
    if (staticMode) {
      const name = segment === 'all_residential' && bedrooms === 'all' ? 'areas' : 'segments';
      const response = await fetch(`./data/${name}.json`, {cache: 'no-store'});
      if (!response.ok) throw new Error('Could not load dataset preview');
      let rows = await response.json();
      if (name === 'segments') rows = rows.filter(row => row.segment === segment && (row.bedrooms || 'all') === bedrooms);
      if (area) rows = rows.filter(row => row.area.toLocaleLowerCase().includes(area.toLocaleLowerCase()));
      rows.sort((a, b) => a.area.localeCompare(b.area));
      data = {rows, count: rows.length, dataset_file: `${name}.csv`};
    } else {
      const response = await fetch(`/api/preview?${query}`);
      if (!response.ok) throw new Error((await response.json()).detail || 'Could not load dataset preview');
      data = await response.json();
    }
    if (serial !== requestNumber) return;
    activeFile = data.dataset_file;
    selectedRows = data.rows;
    selectedFields = activeFile === 'areas.csv'
      ? ['area', 'median_asking_ngn', 'typical_low_ngn', 'typical_high_ngn', 'listing_count', 'month_change_pct']
      : ['source_url', 'source_capture_sha256', 'captured_at', 'segment', 'bedrooms', 'release_month', 'area', 'median_asking_ngn', 'typical_low_ngn', 'typical_high_ngn', 'listing_count', 'month_change_pct'];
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
    const response = await fetch(staticMode ? './data/catalog.json' : '/api/catalog', {cache: 'no-store'});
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
$('segment').addEventListener('change', loadPreview);
$('area').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadPreview, 180); });
$('reset').addEventListener('click', () => { $('segment').value = 'all_residential'; $('area').value = ''; loadPreview(); });
$('csv-link').addEventListener('click', event => {
  if (!staticMode) return;
  event.preventDefault();
  if (!catalog) return;
  const escapeCell = value => `"${String(value ?? '').replaceAll('"', '""')}"`;
  const lines = [selectedFields.join(','), ...selectedRows.map(row => selectedFields.map(field => escapeCell(row[field])).join(','))];
  const blob = new Blob([lines.join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'});
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = `lagos_market_${catalog.release_id}_selection.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
});
start();
if (staticMode) setInterval(async () => {
  try {
    const response = await fetch(`./data/catalog.json?check=${Date.now()}`, {cache: 'no-store'});
    if (response.ok && (await response.json()).release_id !== catalog?.release_id) location.reload();
  } catch (_) { /* Keep the last verified release visible during a network interruption. */ }
}, 300000);
