// The "Sources and data status" window (the dashboard's header menu window), with a "Download CSV" link for the chart
// data of the place and topic on screen, and the AI-use note in its footer.
import { state, onStateChange } from './state.js';
import { currentChartSeries, currentChartTable } from './chart-panel.js';
import { trapTab } from './dialogs.js';

let dialog = null;
let opener = null;
let places = {};
let meta = {};

function csvCell(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

// One row per period: its first day (in a column named "week", "month" or "year"), then one column per series.
// Periods without a value stay empty.
function chartCsv(data) {
  const rows = [[data.x, ...data.series.map((s) => s.name)]];
  data.weeks.forEach((week, i) => rows.push([week, ...data.series.map((s) => s.values[i])]));
  return `${rows.map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
}

// The rows of the chart on screen as CSV text: a view's own chart gives its table (js/dock/), the Drought Monitor's
// chart its weekly values; null when there is no chart.
function csvText() {
  const table = currentChartTable();
  if (table) {
    return `${[table.columns, ...table.rows].map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
  }
  const data = currentChartSeries();
  return data ? chartCsv(data) : null;
}

function placeName() {
  const place = places[state.fips];
  return place ? place.county_name : 'Missouri';
}

// What the chart shows, for the link and the file name: the map view's name.
function chartName() {
  const button = (meta.view_buttons || []).find((b) => b.key === state.view);
  return button ? button.label : state.topic;
}

function slug(text) {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

function fileName() {
  return `missouri-drought-dashboard-${slug(chartName())}-${slug(placeName())}.csv`;
}

function updateCsvLink() {
  const link = document.getElementById('csv-link');
  const what = document.getElementById('csv-what');
  const hasData = csvText() !== null;
  link.hidden = !hasData;
  what.textContent = hasData ? `(chart data: ${placeName()}, ${chartName()})` : '';
}

function downloadCsv(event) {
  event.preventDefault();
  const text = csvText();
  if (text === null) {
    return;
  }
  const blob = new Blob([text], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName();
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function openSources() {
  opener = document.activeElement;
  updateCsvLink();
  dialog.showModal();
}

function closeSources() {
  if (!dialog.open) {
    return false;
  }
  dialog.close();
  return true;
}

export function setupSources(metaData, placesData) {
  meta = metaData;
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
  trapTab(dialog);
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
