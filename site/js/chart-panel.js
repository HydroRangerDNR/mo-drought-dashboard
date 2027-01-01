// The chart in the bottom dock (Chart.js). Every map view has a chart made for its data, a module in js/dock/ (index.js
// there lists them): this file asks for the current view's chart, draws it with its title, color key and note, and
// links it to the map (map-link.js). The Drought Monitor's chart, the weekly share in each category, is drawn here,
// because it is also the look-back's slider (chart-scrub.js); a view with no module in js/dock/ gets its topic's chart
// the same way. (A module that fails, or has nothing for the view, says so in a sentence: another dataset's chart never
// takes its place.)
// That chart: stacked bars, one color per series, a few value ticks, month labels on the date axis, a tooltip with the
// series, week and value, and a vertical cursor line. A chart may also ask for lines ("type": "line"), months or years
// in place of weeks ("x"), and shaded periods with a small label ("marks"). A place with no values at all shows the "no
// history" sentence instead of empty axes.
import { state, onStateChange } from './state.js';
import { dayText, parseDay, monthName, numberText } from './text.js';
import { loadJSON, isConnectionError } from './data.js';
import { dayNumber, periodEnd, markDay, isMultiYear, dateTicks, dateLabel } from './chart-time.js';
import { NEEDS_CONNECTION } from './connection.js';
import { scrubHandle, attachScrub } from './chart-scrub.js';
import { drawChartLine, setChartLine } from './panels.js';
import { onMapHover } from './map-link.js';
import { hasDockChart, loadDockChart, buildDockChart, preloadDockCharts, letGo } from './dock/render.js';

let meta = null;
let chartData = null;
let chart = null;
let drawn = null;         // what the chart on screen shows: { kind: 'view' (its own chart) or 'topic', view, fips }
let drawnKey = null;      // the topic chart drawn last (chart.json key), or null after a view's own chart
// Charts in files of their own (meta.chart_files): chart key -> the file's chart, once loaded.
const fileCharts = new Map();
const failedFiles = new Map(); // chart key -> true when the file could not be fetched for want of a connection

const AXIS_FONT = { family: getComputedStyle(document.body).fontFamily, size: 11 };
const PERIODS = ['week', 'month', 'year'];
const PERIOD_ADJECTIVE = { week: 'Weekly', month: 'Monthly', year: 'Yearly' };
// Above this many values in all, the chart is drawn at once (no grow animation), so a long record shows quickly.
const ANIMATE_MAX = 600;
// Below this height (px) of the value axis, the chart shows only its end and zero labels (afterBuildTicks).
const SHORT_CHART_PX = 90;
// Charts of shares of the place, in percent (the Drought Monitor categories): a fixed 0 to 100% axis labeled 0%, 50%
// and 100%, so a bar's height reads as a share at a glance. Only how it is drawn; the values are the chart's own.
const SHARE_CHARTS = ['Drought'];
const SHARE_STEP = 50;

// The chart.json key of the chart for the current view and topic.
function chartKey() {
  const byView = (meta.chart_view_data || {})[state.view];
  return byView || (meta.chart_topic_data || {})[state.topic] || state.topic;
}

function chartFile(key) {
  return (meta.chart_files || {})[key] || null;
}

// The chart.json entry (or chart file) of a chart key; null while its own file is still loading.
function chartEntry(key) {
  return chartFile(key) ? fileCharts.get(key) || null : (chartData || {})[key] || null;
}

// Loads a chart's own file once, then draws again if that chart is still the one to show. A file that fails is tried
// again the next time its chart is shown.
function loadChartFile(key) {
  failedFiles.delete(key);
  loadJSON(chartFile(key))
    .then((entry) => fileCharts.set(key, entry))
    .catch((error) => {
      console.warn(`The chart file ${chartFile(key)} could not be loaded.`, error);
      failedFiles.set(key, isConnectionError(error));
    })
    .then(() => {
      if (chartKey() === key) draw();
    });
}

// The chart data of the current place and view: {weeks, series: [{name, color, values}], type, x, marks}, or null when
// there is nothing to draw. `weeks` holds the first day of each period (a week, month or year, as `x` says).
export function currentChartSeries() {
  if (!chartData) {
    return null;
  }
  const entry = chartEntry(chartKey());
  if (!entry || !Array.isArray(entry.weeks)) {
    return null;
  }
  const place = (entry.places || {})[state.fips];
  if (!place) {
    return null;
  }
  // One value (or null) per period for every series, also for a series the place has no rows for.
  const series = entry.series.map((s) => {
    const values = place[s.name] || [];
    return {
      name: s.name,
      color: s.color,
      values: entry.weeks.map((week, i) => (Number.isFinite(values[i]) ? values[i] : null)),
    };
  });
  const hasValues = series.some((s) => s.values.some((v) => v !== null));
  if (!hasValues) {
    return null;
  }
  return {
    key: chartKey(),
    weeks: entry.weeks,
    series,
    type: entry.type === 'line' ? 'line' : 'bar',
    x: PERIODS.includes(entry.x) ? entry.x : 'week',
    marks: Array.isArray(entry.marks) ? entry.marks : [],
    // Feature F5 (How rare is this): a chart may ask for a fixed number of decimals in its tooltip (the Palmer index
    // has two, as in the rail); otherwise the tooltip shows at most one, as the Dashboards chart did.
    decimals: Number.isInteger(entry.decimals) ? entry.decimals : null,
  };
}

// A tooltip value: with the chart's own decimals when it names them, else numberText's.
function tooltipNumber(value, decimals) {
  if (decimals === null || !Number.isFinite(value)) {
    return numberText(value);
  }
  return value.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

// A "nice" step (1, 2 or 5 times a power of ten) of at least a sixth of the range, so the axis shows about five labels
// (0, 20, 40, 60, 80 for the Drought Monitor shares; 0, -1, ... -4 feet for groundwater), as the Dashboards chart did.
function niceStep(range) {
  const rough = range / 6;
  const power = 10 ** Math.floor(Math.log10(rough));
  const steps = [1, 2, 5, 10].map((m) => m * power);
  return steps.find((s) => s >= rough) || 10 * power;
}

// Stacked bars: from the lowest stack (sum of the negative values) to the highest one, over all periods.
function stackRange(series, count) {
  let low = 0;
  let high = 0;
  for (let i = 0; i < count; i += 1) {
    let up = 0;
    let down = 0;
    series.forEach((s) => {
      const v = s.values[i];
      if (v > 0) up += v;
      if (v < 0) down += v;
    });
    high = Math.max(high, up);
    low = Math.min(low, down);
  }
  high = high === low ? low + 1 : high;
  return { low, high, step: niceStep(high - low) };
}

// Lines: from the lowest value to the highest, widened to whole steps so both ends of the axis are labeled.
function lineRange(series) {
  let low = Infinity;
  let high = -Infinity;
  series.forEach((s) => s.values.forEach((v) => {
    if (v !== null) {
      low = Math.min(low, v);
      high = Math.max(high, v);
    }
  }));
  if (low === high) {
    low -= 1;
    high += 1;
  }
  const step = niceStep(high - low);
  return { low: Math.floor(low / step) * step, high: Math.ceil(high / step) * step, step };
}

// "Week of Dec 1, 2026", "Dec 2026" or "2026" (tooltip titles, the chart's description).
function periodText(isoDay, x) {
  const d = parseDay(isoDay);
  if (!d) {
    return '';
  }
  if (x === 'year') {
    return String(d.year);
  }
  return x === 'month' ? `${monthName(d.month)} ${d.year}` : `Week of ${dayText(isoDay)}`;
}

// ------------------------------------------------------------------ drawing helpers (Chart.js plugins)
// Draws a thin vertical line at the period under the pointer (the Dashboards chart's cursor line).
const cursorLine = {
  id: 'cursorLine',
  afterDatasetsDraw(c) {
    const active = c.tooltip && c.tooltip.getActiveElements();
    if (!active || !active.length) {
      return;
    }
    const x = active[0].element.x;
    const { top, bottom } = c.chartArea;
    const ctx = c.ctx;
    ctx.save();
    ctx.strokeStyle = 'rgba(50, 50, 50, 0.55)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(Math.round(x) + 0.5, top);
    ctx.lineTo(Math.round(x) + 0.5, bottom);
    ctx.stroke();
    ctx.restore();
  },
};

// Shaded periods behind the bars or lines (at least 2 px wide, so a short spell still shows on a long record), each
// with a small label just above the plot. A label that would run into one already placed is left out; a mark with no
// label continues the labeled spell before it (it is shaded, not labeled).
// Feature F5 (How rare is this): labels are placed in the order of their mark's "priority" (1 first; marks without
// one follow in list order), so on a narrow chart the worst droughts keep their labels (1953-1957, 1980-1981, 2012)
// instead of whichever comes first from the left. Marks listed by time with no priority are labeled as before.
const MARK_MIN_PX = 2;
const LABEL_GAP_PX = 4;

function periodMarks(marks) {
  return {
    id: 'periodMarks',
    beforeDatasetsDraw(c) {
      const { top, bottom, left, right } = c.chartArea;
      const scale = c.scales.x;
      const ctx = c.ctx;
      ctx.save();
      ctx.font = `10px ${AXIS_FONT.family}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      const wanted = []; // { label, center, width, priority, order }
      marks.forEach((mark, order) => {
        let a = Math.max(left, scale.getPixelForValue(mark.from));
        let b = Math.min(right, scale.getPixelForValue(mark.to));
        if (!(b > a - MARK_MIN_PX) || a > right || b < left) {
          return;
        }
        if (b - a < MARK_MIN_PX) {
          const middle = (a + b) / 2;
          a = Math.max(left, middle - MARK_MIN_PX / 2);
          b = Math.min(right, a + MARK_MIN_PX);
        }
        ctx.fillStyle = 'rgba(76, 88, 104, 0.13)';
        ctx.fillRect(a, top, b - a, bottom - top);
        if (mark.label) {
          const width = ctx.measureText(mark.label).width;
          const center = Math.min(Math.max((a + b) / 2, width / 2 + 1), c.width - width / 2 - 1);
          wanted.push({ label: mark.label, center, width, priority: mark.priority, order });
        }
      });
      const placed = []; // [left, right] of each label drawn
      wanted.sort((p, q) => p.priority - q.priority || p.order - q.order).forEach((w) => {
        const l = w.center - w.width / 2;
        const r = w.center + w.width / 2;
        if (placed.some(([pl, pr]) => l < pr + LABEL_GAP_PX && r > pl - LABEL_GAP_PX)) {
          return;
        }
        placed.push([l, r]);
        ctx.fillStyle = '#4C5868';
        ctx.fillText(w.label, w.center, top - 2);
      });
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ the chart
function chartConfig(data) {
  const starts = data.weeks.map(dayNumber);
  const first = starts[0];
  const last = periodEnd(starts[starts.length - 1], data.x);
  const multiYear = isMultiYear(first, last);
  const isLine = data.type === 'line';
  const isShare = !isLine && SHARE_CHARTS.includes(data.key);
  const { low, high, step } = isShare ? { low: 0, high: 100, step: SHARE_STEP }
    : isLine ? lineRange(data.series) : stackRange(data.series, data.weeks.length);
  const unit = isShare ? '%' : '';
  // Stacked bars of categories listed mildest first (D0 to D4, Moderate to Extreme) stack the worst at the bottom, as
  // the approved design does, so the most severe share sits on the axis and is read from zero. Chart.js stacks the
  // datasets in their order, so they are given worst first; the tooltip still lists them mildest first.
  const stackWorstFirst = !isLine && data.series.length > 1;
  const valueCount = data.series.length * data.weeks.length;
  const marks = data.marks
    .map((m) => ({
      from: markDay(m.from, false),
      to: markDay(m.to, true),
      label: m.label ? String(m.label) : '',
      priority: Number.isFinite(m.priority) ? m.priority : Infinity,
    }))
    .filter((m) => Number.isFinite(m.from) && Number.isFinite(m.to));
  // Each value sits in the middle of its period. `i` is its place in the list (the line thinning drops points, so the
  // tooltip cannot count on the position of the point it shows).
  const points = (values) => values.map((v, i) => ({ x: (starts[i] + periodEnd(starts[i], data.x)) / 2, y: v, i }));
  const datasets = data.series.map((s) => (isLine
    ? {
      label: s.name,
      data: points(s.values),
      borderColor: s.color,
      backgroundColor: s.color,
      borderWidth: 1.5,
      pointRadius: 0,
      pointHoverRadius: 3,
      // A gap in the record stays a gap.
      spanGaps: false,
    }
    : {
      label: s.name,
      data: points(s.values),
      backgroundColor: s.color,
      borderWidth: 0,
      barPercentage: 1,
      categoryPercentage: 0.92,
    }));
  if (stackWorstFirst) {
    datasets.reverse();
  }
  return {
    type: isLine ? 'line' : 'bar',
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      // The values are already {x, y} in axis units: telling Chart.js so skips its reading pass (and lets it thin
      // long lines).
      parsing: false,
      normalized: true,
      animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches || valueCount > ANIMATE_MAX
        ? false : { duration: 250 },
      // Room above the bars for the period marks' labels (such as "2012"), when the chart has any.
      layout: { padding: { top: marks.length ? 21 : 8, right: 4, bottom: 2, left: 9 } },
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        // On a line with more points than pixels, keep each pixel's lowest and highest value (looks the same, draws
        // much faster). Bars are left as they are.
        decimation: { enabled: isLine, algorithm: 'min-max' },
        tooltip: {
          backgroundColor: 'rgba(255, 255, 255, 0.97)',
          borderColor: '#BFBFBF',
          borderWidth: 1,
          titleColor: '#151515',
          bodyColor: '#323232',
          titleFont: { ...AXIS_FONT, size: 12, weight: '600' },
          bodyFont: { ...AXIS_FONT, size: 12 },
          cornerRadius: 0,
          boxPadding: 4,
          // Leave out series with no value in that period, so the tooltip never shows an empty number.
          filter: (item) => Number.isFinite(item.raw.y),
          itemSort: (a, b) => (stackWorstFirst ? b.datasetIndex - a.datasetIndex : a.datasetIndex - b.datasetIndex),
          callbacks: {
            title: (items) => (items.length ? periodText(data.weeks[items[0].raw.i], data.x) : ''),
            label: (item) => `${item.dataset.label}: ${tooltipNumber(item.raw.y, data.decimals)}${unit}`,
          },
        },
      },
      scales: {
        x: {
          type: 'linear',
          stacked: !isLine,
          min: first,
          max: last,
          // The periods already fill the axis from the first one's start to the last one's end; no extra margins.
          offset: false,
          grid: { display: false, drawTicks: false },
          border: { display: true, color: '#BDBDBD' },
          afterBuildTicks: (scale) => {
            scale.ticks = dateTicks(first, last, scale.width);
          },
          ticks: {
            autoSkip: false,
            maxRotation: 0,
            padding: 6,
            color: '#323232',
            font: AXIS_FONT,
            callback: (value, index) => dateLabel(value, multiYear, index === 0),
          },
        },
        y: {
          stacked: !isLine,
          min: low,
          max: high,
          grid: { color: 'rgb(227, 231, 235)', drawTicks: false },
          border: { display: true, color: '#BDBDBD' },
          // In the short chart dock, keep only the lowest, zero and highest labels so they do not crowd.
          afterBuildTicks: (scale) => {
            if (scale.height < SHORT_CHART_PX && scale.ticks.length > 3) {
              const last = scale.ticks.length - 1;
              scale.ticks = scale.ticks.filter((t, i) => i === 0 || i === last || t.value === 0);
            }
          },
          ticks: {
            stepSize: step,
            // Show every step; the steps were chosen so the labels fit.
            autoSkip: false,
            includeBounds: false,
            padding: 4,
            color: '#323232',
            font: AXIS_FONT,
            callback: (value) => `${numberText(value)}${unit}`,
          },
        },
      },
    },
    plugins: [cursorLine, scrubHandle, ...(marks.length ? [periodMarks(marks)] : [])],
  };
}

// What the dock shows for the view and place the page is on: 'view' (the view's own chart), 'topic' (the weekly chart
// of this file), or null (a sentence, or the chart is still loading and an older one may be on screen).
function onScreen() {
  return chart && drawn && drawn.view === dockView() && drawn.fips === state.fips ? drawn.kind : null;
}

// The chart on screen as a new Chart.js config, for the printed page (features/print.js draws it again at print
// resolution, width x height px); null when the dock shows a sentence or is still loading its chart.
export function chartConfigNow(width, height) {
  const at = onScreen();
  if (at === 'view') {
    const spec = buildDockChart(shown.loaded, { ...shown.place, width, height, phone: false, print: true });
    return spec && spec.config ? spec.config : null;
  }
  return at === 'topic' ? chartConfig(currentChartSeries()) : null;
}

// The note of the chart as printed: a view's own chart is asked again for the printed page, where there is nothing to
// point at or click. Null for the weekly chart, whose note is the one on screen.
export function chartNoteForPrint() {
  return onScreen() === 'view' ? buildDockChart(shown.loaded, { ...shown.place, phone: false, print: true }).note || '' : null;
}

// The numbers behind the chart on screen, for the CSV download: { columns, rows }, or null when there is no chart. A
// view's own chart gives its table; the weekly chart has a row per period: its first day (in a column named "week",
// "month" or "year"), then a column per series, empty where a period has no value.
export function currentChartTable() {
  const at = onScreen();
  if (at === 'view') {
    return shown.spec.table || null;
  }
  if (at !== 'topic') {
    return null;
  }
  const data = currentChartSeries();
  return {
    columns: [data.x, ...data.series.map((s) => s.name)],
    rows: data.weeks.map((week, i) => [week, ...data.series.map((s) => s.values[i])]),
  };
}

// "Dec 1, 2026", "Dec 2026" or "2026": the first and last period in the chart's description.
function spanText(isoDay, x) {
  return x === 'week' ? dayText(isoDay) : periodText(isoDay, x);
}

function clearChart() {
  if (chart) {
    chart.destroy();
    chart = null;
  }
  drawn = null;
  shown = null;
  letGo();
  attachScrub(null);
}

function showSentence(text) {
  document.getElementById('chart').hidden = true;
  const empty = document.getElementById('chart-empty');
  empty.hidden = false;
  empty.textContent = text;
}

function showCanvas(description) {
  const canvas = document.getElementById('chart');
  canvas.hidden = false;
  canvas.setAttribute('aria-label', description);
  document.getElementById('chart-empty').hidden = true;
  return canvas;
}

// The chart of a topic, or of a view named in meta.chart_view_data (the Drought Monitor's, and the fallback).
function drawTopicChart() {
  const key = chartKey();
  // A chart in a file of its own: blank until the file is in (then this runs again).
  if (chartFile(key) && !fileCharts.has(key) && drawnKey !== key) {
    loadChartFile(key);
  }
  const loading = Boolean(chartFile(key)) && !fileCharts.has(key) && !failedFiles.has(key);
  const data = loading ? null : currentChartSeries();
  drawnKey = key;
  clearChart();
  document.getElementById('dock').classList.remove('tailored');
  drawChartLine();
  if (!data) {
    // Offline, a chart file that was never stored on this device says so, not that there is no history.
    const noHistory = failedFiles.get(key) ? NEEDS_CONNECTION : (meta.no_data || {}).chart || '';
    showSentence(chartData && !loading ? noHistory : '');
    return;
  }
  const series = data.series.map((s) => s.name).join(', ');
  const from = spanText(data.weeks[0], data.x);
  const to = spanText(data.weeks[data.weeks.length - 1], data.x);
  const canvas = showCanvas(`${PERIOD_ADJECTIVE[data.x]} chart: ${series}, ${from} to ${to}`);
  chart = new window.Chart(canvas, chartConfig(data));
  drawn = { kind: 'topic', view: dockView(), fips: state.fips };
  attachScrub(chart);
}

// ------------------------------------------------------------------ the views' own charts (js/dock/)
const PHONE = window.matchMedia('(max-width: 900px)');
const REBUILD_WIDTH = 60;   // a chart is laid out again (labels, bars per column) when its width or height changes by
const REBUILD_HEIGHT = 12;  // this many px
const BLANK_AFTER_MS = 200; // while a new view's chart loads, the old view's chart goes away after this long
const LOADING = 'Loading the chart.';
const FAILED = 'The chart could not be drawn. Please reload the page.';

let mode = null;           // a mode that takes the place of the view's chart ("change", features/change.js), or null
let counties = new Map();  // fips -> the county's properties (counties.geojson; its names alone without that file)
let shown = null;          // the view chart on screen: { loaded, place, spec, width, height (of its box, px) }
let draws = 0;             // counts draws, so a slow file never draws over a newer view
let settled = Promise.resolve();   // done when the last draw asked for is on screen
let mapPlace = null;       // the place under the pointer on the map (map-link.js), or null

function dockView() {
  return mode || state.view;
}

// The name of the chart's dataset: the map view's key, or "change" (Better or worse).
export function currentChartView() {
  return dockView();
}

// Resolves when the chart of the view and place on the page is drawn (or its sentence shown).
export async function chartSettled() {
  let waiting;
  do {
    waiting = settled;
    await waiting;
  } while (waiting !== settled);
}

// The counties by FIPS code. Without their shapes (counties.geojson) the charts still need their names, which
// places.json has: a county's chart must never call it "Missouri".
function countyList(shapes, places) {
  if (shapes && shapes.features) {
    return new Map(shapes.features.map((f) => [f.properties.fips, f.properties]));
  }
  return new Map(Object.entries(places || {}).filter(([fips]) => fips !== meta.statewide_fips)
    .map(([fips, { county, county_name }]) => [fips, { fips, county, county_name }]));
}

// The place and room a chart is built for (js/dock/README.md). The name is null for a county no file names.
function placeNow() {
  const box = document.getElementById('chart-box').getBoundingClientRect();
  const statewide = state.fips === meta.statewide_fips;
  const county = statewide ? null : counties.get(state.fips) || null;
  return {
    view: dockView(), fips: state.fips, statewide, county, counties, meta, phone: PHONE.matches, print: false,
    name: statewide ? 'Missouri' : (county && county.county_name) || null, width: box.width, height: box.height,
  };
}

// Builds a view's chart for the room it really gets: the line above it (a title of one line or two, a color key) is
// put up first, because it decides how tall the chart is.
function buildToFit(loaded, place) {
  const first = buildDockChart(loaded, place);
  if (!first) {
    throw new Error('its module gave no chart and no sentence');
  }
  document.getElementById('dock').classList.add('tailored');
  setChartLine(first);
  const room = placeNow();
  if (room.width === place.width && room.height === place.height) {
    return { spec: first, place };
  }
  const spec = buildDockChart(loaded, room);
  setChartLine(spec);
  return { spec, place: room };
}

async function drawViewChart() {
  const mine = draws;
  const blank = setTimeout(() => {
    if (mine === draws) {
      showSentenceAlone(LOADING);
    }
  }, BLANK_AFTER_MS);
  const asked = placeNow();
  try {
    if (!asked.name) {
      throw new Error(`no file names the county ${asked.fips}`);
    }
    const loaded = await loadDockChart(asked);
    if (mine === draws) {
      showViewChart(loaded, asked);
    }
  } catch (error) {
    console.warn(`The chart of the ${asked.view} view could not be drawn.`, error);
    if (mine === draws) {
      // Never the topic's chart in its place: that one is about another dataset.
      showSentenceAlone(navigator.onLine ? FAILED : NEEDS_CONNECTION);
    }
  } finally {
    clearTimeout(blank);
  }
}

function showSentenceAlone(text) {
  clearChart();
  setChartLine({});
  showSentence(text);
}

function showViewChart(loaded, asked) {
  const { spec, place } = buildToFit(loaded, asked);
  clearChart();
  drawnKey = null;
  if (!spec.config) {
    showSentence(loaded.offline ? NEEDS_CONNECTION : spec.empty || (meta.no_data || {}).chart || '');
    return;
  }
  const canvas = showCanvas([spec.title, spec.summary].filter(Boolean).join('. '));
  chart = new window.Chart(canvas, spec.config);
  drawn = { kind: 'view', view: place.view, fips: place.fips };
  const box = document.getElementById('chart-box');
  shown = { loaded, place, spec, width: box.clientWidth, height: box.clientHeight };
  markMapPlace();
  // The Drought Monitor's look-back handle belongs to its own chart, not to a mode's (chart-scrub.js goes by the view).
  attachScrub(mode ? null : chart);
}

function draw() {
  draws += 1;
  if (hasDockChart(dockView())) {
    settled = drawViewChart();
  } else {
    drawTopicChart();
    settled = Promise.resolve();
  }
}

// Shows the chart of a mode in place of the view's (null: the view's again). Draws again also for the same mode, for a
// mode whose chart follows a setting of its own (the start week of Better or worse).
export function setDockMode(name) {
  if (name || mode) {
    mode = name;
    draw();
  }
}

function followSize() {
  const box = document.getElementById('chart-box');
  if (!('ResizeObserver' in window)) {
    return;
  }
  new ResizeObserver(() => {
    if (shown && box.clientWidth && (Math.abs(box.clientWidth - shown.width) > REBUILD_WIDTH
      || Math.abs(box.clientHeight - shown.height) > REBUILD_HEIGHT)) {
      draw();
    }
  }).observe(box);
}

// The place under the pointer on the map gets an outline in the chart (dock/render.js mapMark).
function markMapPlace() {
  if (chart && shown && shown.spec.elementsOf && chart.$mapPlace !== mapPlace) {
    chart.$mapPlace = mapPlace;
    chart.draw();
  }
}

// Loads every view's chart in idle moments, so switching views later shows the chart at once (main.js).
export function preloadCharts() {
  return preloadDockCharts(placeNow());
}

export async function setupChart(metaData) {
  meta = metaData;
  window.Chart.defaults.font.family = AXIS_FONT.family;
  const [topics, shapes, places] = await Promise.all([
    loadJSON('chart.json').catch((error) => {
      console.warn('Chart data could not be loaded.', error);
      return {};
    }),
    loadJSON('counties.geojson').catch(() => null),
    loadJSON('places.json').catch(() => null),
  ]);
  chartData = topics;
  counties = countyList(shapes, places);
  draw();
  // A font that arrives late (main.js waits a second for it) is in the page's text at once but not in a drawn canvas.
  if (document.fonts.status !== 'loaded') {
    document.fonts.ready.then(draw);
  }
  followSize();
  onMapHover((place) => {
    mapPlace = place;
    markMapPlace();
  });
  onStateChange(draw);
}
