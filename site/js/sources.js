// The "Sources and data status" window (the dashboard's header menu window), with a "Download CSV" link for the chart
// data of the place and topic on screen, and the AI-use note in its footer.
import { state, onStateChange } from './state.js';
import { currentChartSeries } from './chart-panel.js';

let dialog = null;
let opener = null;
let places = {};

function csvCell(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

// One row per week: week, then one column per series. Weeks without a value stay empty.
function chartCsv(data) {
  const rows = [['week', ...data.series.map((s) => s.name)]];
  data.weeks.forEach((week, i) => rows.push([week, ...data.series.map((s) => s.values[i])]));
  return `${rows.map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
}

function placeName() {
  const place = places[state.fips];
  return place ? place.county_name : 'Missouri';
}

function fileName() {
  const name = placeName().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return `missouri-drought-dashboard-${state.topic.toLowerCase()}-${name}.csv`;
}

function updateCsvLink() {
  const link = document.getElementById('csv-link');
  const what = document.getElementById('csv-what');
  const data = currentChartSeries();
  link.hidden = !data;
  what.textContent = data ? `(chart data: ${placeName()}, ${state.topic})` : '';
}

function downloadCsv(event) {
  event.preventDefault();
  const data = currentChartSeries();
  if (!data) {
    return;
  }
  const blob = new Blob([chartCsv(data)], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName();
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Tab and Shift+Tab cycle through the window's controls and never leave it while it is open.
function keepTabInside(event) {
  if (event.key !== 'Tab') {
    return;
  }
  const stops = [...dialog.querySelectorAll('a[href], button, [tabindex="0"]')]
    .filter((el) => !el.hidden && el.offsetParent !== null);
  const first = stops[0];
  const last = stops[stops.length - 1];
  if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
    event.preventDefault();
    first.focus();
  }
}

export function openSources() {
  opener = document.activeElement;
  updateCsvLink();
  dialog.showModal();
}

export function closeSources() {
  if (!dialog.open) {
    return false;
  }
  dialog.close();
  return true;
}

export function setupSources(meta, placesData) {
  places = placesData;
  dialog = document.getElementById('sources');
  // sources_html is written by the data pipeline (values escaped there) and is meant to be inserted as HTML.
  document.getElementById('sources-body').innerHTML = meta.sources_html || '';
  document.getElementById('sources-close').addEventListener('click', closeSources);
  document.getElementById('csv-link').addEventListener('click', downloadCsv);
  // A click on the dark backdrop (outside the window) closes it.
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) {
      closeSources();
    }
  });
  dialog.addEventListener('keydown', keepTabInside);
  dialog.addEventListener('close', () => {
    if (opener && opener.focus) {
      opener.focus();
    }
  });
  onStateChange(() => {
    if (dialog.open) {
      updateCsvLink();
    }
  });
}
