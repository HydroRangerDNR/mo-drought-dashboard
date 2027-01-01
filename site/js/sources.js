// The "Sources and data status" window (the dashboard's header menu window), with a "Download CSV" link for the chart
// data of the place and topic on screen, and the AI-use note in its footer.
import { state, onStateChange } from './state.js';
import { currentChartTable, currentChartView, chartSettled } from './chart-panel.js';
import { trapTab } from './dialogs.js';

let dialog = null;
let opener = null;
let places = {};
let meta = {};

function csvCell(value) {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

// The numbers of the chart on screen as CSV text (chart-panel.js); null when there is no chart.
function csvText() {
  const table = currentChartTable();
  return table && `${[table.columns, ...table.rows].map((row) => row.map(csvCell).join(',')).join('\r\n')}\r\n`;
}

function placeName() {
  const place = places[state.fips];
  return place ? place.county_name : 'Missouri';
}

// What the chart shows, for the link and the file name: the map view's name, or that of the mode on it.
const MODE_NAMES = { change: 'Better or worse' };   // features/change.js names its own button

function chartName() {
  const view = currentChartView();
  const button = (meta.view_buttons || []).find((b) => b.key === view);
  return MODE_NAMES[view] || (button ? button.label : state.topic);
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

// The link as the chart is now, and again once a chart that is still loading is drawn.
function followChart() {
  updateCsvLink();
  chartSettled().then(updateCsvLink);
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
  followChart();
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
      followChart();
    }
  });
}
