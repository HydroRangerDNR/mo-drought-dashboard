// Print this view: a one-page US Letter report (portrait) of the place and map view on screen, to print or to save as
// a PDF from the browser's print dialog. The header menu's "Print this view" opens the print dialog with it; Ctrl+P
// (Cmd+P) prints the same page, because the page is built when the browser starts printing (beforeprint) and the
// print stylesheet (css/print.css) shows only it.
// On the page: the dashboard title, the place, the topic and view and the data date; the map of the view (an SVG
// picture drawn from the data files, print-map.js) with its legend; the headline, takeaway and numbers panels as on
// screen (with the NWS drought statement line when the place has one); the chart, drawn again at print resolution,
// with its title and note; and a footer with the link to this view, the provisional-data line and the AI-use note.
// Every part is read from what the page shows or has loaded, so it works for every topic, view and place, and offline
// it prints from the stored data (a part that cannot be loaded is left out or says so).
import { chartConfigNow } from '../chart-panel.js';
import { viewKind, viewFile } from '../map-views.js';
import { mapPicture, siteFile } from './print-map.js';
import { thisWeekHeadline } from './headline.js';

const MAP_WIDTH = 420; // px; css/print.css gives the map box the same size
const MAP_HEIGHT = 370;
const CHART_WIDTH = 739;
const CHART_HEIGHT = 180;
const CHART_RESOLUTION = 3; // the chart picture has three image pixels per CSS pixel (288 per inch)
const SMALLEST_ZOOM = 0.6;
const PROVISIONAL = 'Data are provisional. Sources: see the Sources window on the site.';
const NO_MAP_COLORS = 'The map colors for this view could not be loaded.';

let ctx = null;
let root = null;
let skipNextBuild = false; // "Print this view" has just built the page; the browser's beforeprint need not again
const loaded = new Map(); // data path -> file, once loaded (the page is built at once when the browser prints)

// ------------------------------------------------------------------ data
// Loads a data file into `loaded`; resolves to the file, or null when it cannot be loaded (offline, missing).
function remember(path) {
  if (!path) {
    return Promise.resolve(null);
  }
  return ctx.loadJSON(path)
    .then((file) => {
      loaded.set(path, file);
      return file;
    })
    .catch(() => null);
}

// The file the map picture of a view needs: the view's own file, or the streamgages or wells of a site view.
function pictureFile(view) {
  return siteFile(view) || viewFile(view);
}

// Loads what the printed page of the current view needs.
function prepare() {
  return Promise.all(['counties.geojson', 'outline.geojson', pictureFile(ctx.state.view)].map(remember));
}

// A chart in a file of its own (meta.chart_files) is drawn a moment after its view is shown: wait for the rail
// chart, up to 3 seconds.
function chartSettled() {
  return new Promise((resolve) => {
    const started = Date.now();
    const check = () => {
      const drawn = window.Chart && window.Chart.getChart(document.getElementById('chart'));
      const empty = document.getElementById('chart-empty');
      if (drawn || (empty && !empty.hidden && empty.textContent) || Date.now() - started > 3000) {
        resolve();
      } else {
        setTimeout(check, 100);
      }
    };
    check();
  });
}

// ------------------------------------------------------------------ the parts of the page
function div(className, html) {
  const el = document.createElement('div');
  el.className = className;
  if (html !== undefined) {
    el.innerHTML = html;
  }
  return el;
}

// The HTML of a panel on screen (written by the data pipeline, or the panel's "no data" sentence). The printed map is
// always this week's, so the look-back's marks for a past week (playback.js: the "Showing <date>" badge, the dashed
// line note and the past week's shares) are left out, and the legend prints this week's shares.
function panelHtml(id) {
  const el = document.getElementById(id);
  if (!el) {
    return '';
  }
  const copy = el.cloneNode(true);
  copy.querySelectorAll('.lookback-badge, .lookback-note, .lookback-share').forEach((mark) => mark.remove());
  return copy.innerHTML;
}

function placeName(counties) {
  if (ctx.state.statewide || !counties) {
    return 'Missouri';
  }
  const county = counties.features.find((f) => f.properties.fips === ctx.state.county);
  return county ? county.properties.county_name : 'Missouri';
}

function viewLabel() {
  const button = (ctx.meta.view_buttons || []).find((b) => b.key === ctx.state.view);
  return button ? `${ctx.state.topic}: ${button.label}` : ctx.state.topic;
}

function header(counties) {
  const head = div('pr-head');
  const left = div('pr-head-left');
  const title = div('pr-title');
  title.textContent = ctx.meta.title || 'Missouri Drought Dashboard';
  const date = div('pr-date');
  date.textContent = ctx.meta.subtitle || '';
  left.append(title, date);
  const right = div('pr-head-right');
  const place = div('pr-place');
  place.textContent = placeName(counties);
  const view = div('pr-view');
  view.textContent = viewLabel();
  right.append(place, view);
  head.append(left, right);
  return head;
}

// The map picture, or the counties and outline alone with a sentence when the view's file could not be loaded.
function mapBox() {
  const box = div('pr-map');
  const counties = loaded.get('counties.geojson');
  const outline = loaded.get('outline.geojson');
  if (!counties || !outline) {
    box.append(div('pr-map-missing', NO_MAP_COLORS));
    return box;
  }
  const view = ctx.state.view;
  const viewData = loaded.get(pictureFile(view)) || null;
  box.append(mapPicture({
    meta: ctx.meta,
    view,
    kind: viewKind(view),
    viewData,
    counties,
    outline,
    selectedFips: ctx.state.statewide ? null : ctx.state.county,
    width: MAP_WIDTH,
    height: MAP_HEIGHT,
  }));
  if (!viewData) {
    box.append(div('pr-map-missing', NO_MAP_COLORS));
  }
  return box;
}

// The rail chart drawn again, larger and at print resolution, as a picture. Without chart data: the chart's "no data"
// sentence as on screen.
function chartPicture() {
  const config = chartConfigNow(CHART_WIDTH);
  if (!config) {
    const sentence = div('pr-chart-empty');
    const empty = document.getElementById('chart-empty');
    sentence.textContent = empty ? empty.textContent : '';
    return sentence;
  }
  const stage = div('pr-chart-stage');
  const canvas = document.createElement('canvas');
  canvas.width = CHART_WIDTH;
  canvas.height = CHART_HEIGHT;
  canvas.style.width = `${CHART_WIDTH}px`;
  canvas.style.height = `${CHART_HEIGHT}px`;
  stage.append(canvas);
  document.body.append(stage);
  config.options = {
    ...config.options, responsive: false, animation: false, devicePixelRatio: CHART_RESOLUTION, events: [],
  };
  const chart = new window.Chart(canvas, config);
  const picture = document.createElement('img');
  picture.className = 'pr-chart-img';
  picture.alt = document.getElementById('chart').getAttribute('aria-label') || '';
  picture.src = chart.toBase64Image('image/png');
  chart.destroy();
  stage.remove();
  return picture;
}

function footer() {
  const foot = div('pr-foot');
  const link = document.createElement('a');
  link.className = 'pr-link';
  link.href = window.location.href;
  link.textContent = window.location.href;
  const provisional = div('pr-line');
  provisional.textContent = PROVISIONAL;
  const ai = div('pr-line');
  const note = document.querySelector('#sources .sources-ai');
  ai.textContent = note ? note.textContent : '';
  foot.append(link, provisional, ai);
  return foot;
}

// A box of fixed height whose content is shrunk (CSS zoom, in steps) until it fits, so the page never runs onto a
// second sheet however long a panel's text is.
function fitBox(className, children) {
  const box = div(`pr-box ${className}`);
  const inner = div('pr-fit');
  inner.append(...children);
  box.append(inner);
  return box;
}

function shrinkToFit(box) {
  const inner = box.querySelector('.pr-fit');
  let zoom = 1;
  inner.style.zoom = '';
  while (inner.scrollHeight * zoom > box.clientHeight && zoom > SMALLEST_ZOOM) {
    zoom = Math.round((zoom - 0.04) * 100) / 100;
    inner.style.zoom = String(zoom);
  }
}

// ------------------------------------------------------------------ building the page
function stateKey() {
  return `${ctx.state.topic}|${ctx.state.view}|${ctx.state.county}`;
}

// Builds the printed page from what is on screen and loaded now (no waiting, so it also works inside beforeprint).
function build() {
  const counties = loaded.get('counties.geojson');
  const legend = fitBox('pr-legend-box', [div('pr-legend', panelHtml('legend'))]);
  const left = div('pr-left');
  left.append(mapBox(), legend);
  // While the look-back shows a past week, the headline on screen is that week's; the printed map is this week's.
  const hero = thisWeekHeadline() || panelHtml('hero');
  const right = fitBox('pr-right', [
    div('pr-hero', hero), div('pr-take', panelHtml('take')), div('pr-nums', panelHtml('nums')),
  ]);
  const main = div('pr-main');
  main.append(left, right);
  const chart = fitBox('pr-chart', [
    div('pr-chart-title', panelHtml('chart-title')), div('pr-chart-key', panelHtml('chart-key')), chartPicture(), div('pr-chart-note', panelHtml('chart-note')),
  ]);
  const foot = fitBox('pr-footer', [footer()]);
  const page = div('pr-page');
  page.append(header(counties), main, chart, foot);
  root.replaceChildren(page);
  // Lay the page out off screen (the print stylesheet uses the same sizes) to shrink any box that is too full.
  root.classList.add('pr-measuring');
  [legend, right, chart, foot].forEach(shrinkToFit);
  root.classList.remove('pr-measuring');
  // For the automated tests: which view the printed page shows.
  root.dataset.built = stateKey();
}

// Ctrl+P (Cmd+P) or the browser's Print menu: build the page for what is on screen now.
function beforePrint() {
  if (!skipNextBuild) {
    build();
  }
}

// "Print this view": wait for the view's data and chart, build the page, and open the print dialog. (The browser
// fires beforeprint inside window.print(), so the page just built is not built twice.)
async function printView() {
  await prepare();
  await chartSettled();
  build();
  skipNextBuild = true;
  window.print();
  skipNextBuild = false;
}

// ------------------------------------------------------------------ hooks
export function setup(context) {
  ctx = context;
  const sheet = document.createElement('link');
  sheet.rel = 'stylesheet';
  sheet.href = 'css/print.css';
  document.head.append(sheet);
  root = document.createElement('section');
  root.id = 'print-report';
  root.className = 'print-report';
  root.setAttribute('aria-label', 'Printed page');
  document.body.append(root);
  window.addEventListener('beforeprint', beforePrint);
  // Keep the data of the view on screen loaded, so a print started with Ctrl+P has it at once.
  prepare();
  ctx.state.subscribe((state, changed) => {
    if (changed.view) {
      prepare();
    }
  });
}

export function menuItems() {
  return [{ label: 'Print this view', onSelect: printView }];
}
