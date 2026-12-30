// The chart in the bottom dock (Chart.js). Like the Dashboards serial chart it replaces: stacked bars, one color per
// series, no legend, about five value ticks, month labels on the date axis ("2026" at January, then "Mar", "May",
// ...), a tooltip with the series, week and value, and a vertical cursor line.
// Which data: the current map view's chart when meta.chart_view_data names one, otherwise the topic's
// (meta.chart_topic_data; the Outlook topic charts the Drought data). A chart is read from chart.json, or, when
// meta.chart_files names a file of its own for it, from that file, loaded when first shown. A chart may also ask for
// lines ("type": "line"), months or years in place of weeks ("x"), and shaded periods with a small label ("marks",
// such as the 1954 and 2012 droughts). A long record (back to 1895) gets year or decade labels spaced to fit the
// chart, and is drawn without animation and with Chart.js's line thinning, so it stays quick. A place with no values
// at all shows the "no history" sentence instead of empty axes.
import { state, onStateChange } from './state.js';
import { dayText, parseDay, monthName, numberText } from './text.js';
import { loadJSON, isConnectionError } from './data.js';
import { NEEDS_CONNECTION } from './connection.js';
import { scrubHandle, attachScrub, refreshScrub } from './chart-scrub.js';

let meta = null;
let chartData = null;
let chart = null;
let drawnKey = null;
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
// A monthly date axis needs about this many pixels per month for its labels; narrower, it labels every other month.
const MONTH_PX = 44;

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

// ------------------------------------------------------------------ the date axis
// The date axis counts days. A bar covers its period, from the period's first day to the next period's, as on the
// Dashboards date axis, so labels sit at the true start of each month or year.
const DAY_MS = 24 * 60 * 60 * 1000;

function dayNumber(isoDay) {
  const d = parseDay(isoDay);
  return d ? Date.UTC(d.year, d.month, d.day) / DAY_MS : NaN;
}

// The first day after a period that starts on `day` (a day number).
function periodEnd(day, x) {
  if (x === 'week') {
    return day + 7;
  }
  const d = new Date(day * DAY_MS);
  const next = x === 'year'
    ? Date.UTC(d.getUTCFullYear() + 1, 0, 1)
    : Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1);
  return next / DAY_MS;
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

// A mark's date as a day number: "1954", "1954-06" or "1954-06-15". An end date given as a year or a month means the
// end of that year or month, so {"from": "1953", "to": "1956"} shades 1953 through 1956.
function markDay(text, isEnd) {
  const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/.exec(String(text || ''));
  if (!m) {
    return NaN;
  }
  const year = Number(m[1]);
  const month = m[2] ? Number(m[2]) - 1 : null;
  const day = m[3] ? Number(m[3]) : null;
  if (!isEnd) {
    return Date.UTC(year, month ?? 0, day ?? 1) / DAY_MS;
  }
  if (day !== null) {
    return Date.UTC(year, month, day) / DAY_MS + 1;
  }
  return (month !== null ? Date.UTC(year, month + 1, 1) : Date.UTC(year + 1, 0, 1)) / DAY_MS;
}

// Ticks at the first day of every month (step 1), or of every other month (step 2: Jan, Mar, May, ...), between first
// and last (day numbers).
function monthTicks(first, last, step) {
  const ticks = [];
  const start = new Date(first * DAY_MS);
  let year = start.getUTCFullYear();
  let month = start.getUTCMonth() + 1;
  for (;;) {
    if (month > 11) {
      year += 1;
      month -= 12;
    }
    const day = Date.UTC(year, month, 1) / DAY_MS;
    if (day > last) {
      return ticks;
    }
    if (month % step === 0) {
      ticks.push({ value: day });
    }
    month += 1;
  }
}

// Ticks on January 1 every `step` years (years divisible by the step: 1900, 1920, ...).
function yearTicks(first, last, step) {
  const ticks = [];
  const firstYear = new Date(first * DAY_MS).getUTCFullYear();
  for (let year = Math.ceil(firstYear / step) * step; ; year += step) {
    const day = Date.UTC(year, 0, 1) / DAY_MS;
    if (day > last) {
      return ticks;
    }
    if (day >= first) {
      ticks.push({ value: day });
    }
  }
}

// Up to about two and a half years: every month, or every other month where months are too narrow for a label. Longer: whole years, every 1, 2
// or 5 years, or every decade or two for a record back to 1895, whichever leaves about 40 px per label.
const YEAR_STEPS = [1, 2, 5, 10, 20, 50];
const LABEL_PX = 40;

function isMultiYear(first, last) {
  return (last - first) / 365.25 > 2.5;
}

function dateTicks(first, last, width) {
  if (!isMultiYear(first, last)) {
    const months = (last - first) / 30.44;
    return monthTicks(first, last, width / months >= MONTH_PX ? 1 : 2);
  }
  const years = (last - first) / 365.25;
  const fit = Math.max(1, Math.floor(width / LABEL_PX));
  const step = YEAR_STEPS.find((s) => years / s <= fit) || YEAR_STEPS[YEAR_STEPS.length - 1];
  return yearTicks(first, last, step);
}

// "Jan 2026" at January and on the first label (so the axis always names its year), the short month name elsewhere;
// just the year on a multi-year axis.
function dateLabel(day, multiYear, isFirst) {
  const date = new Date(day * DAY_MS);
  if (multiYear) {
    return String(date.getUTCFullYear());
  }
  const month = monthName(date.getUTCMonth());
  return date.getUTCMonth() === 0 || isFirst ? `${month} ${date.getUTCFullYear()}` : month;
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

// The rail chart as it is drawn now, as a new Chart.js config, for the printed page (features/print.js draws it again
// at print resolution); null when the chart shows no data.
export function chartConfigNow() {
  const data = currentChartSeries();
  return data ? chartConfig(data) : null;
}

// "Dec 1, 2026", "Dec 2026" or "2026": the first and last period in the chart's description.
function spanText(isoDay, x) {
  return x === 'week' ? dayText(isoDay) : periodText(isoDay, x);
}

function draw() {
  const canvas = document.getElementById('chart');
  const empty = document.getElementById('chart-empty');
  const key = chartKey();
  // A chart in a file of its own: blank until the file is in (then this runs again).
  const loading = Boolean(chartFile(key)) && !fileCharts.has(key) && !failedFiles.has(key);
  if (loading && drawnKey !== key) {
    loadChartFile(key);
  }
  const data = loading ? null : currentChartSeries();
  drawnKey = key;
  if (chart) {
    chart.destroy();
    chart = null;
  }
  attachScrub(null);
  if (!data) {
    canvas.hidden = true;
    empty.hidden = false;
    // Offline, a chart file that was never stored on this device says so, not that there is no history.
    const noHistory = failedFiles.get(key) ? NEEDS_CONNECTION : (meta.no_data || {}).chart || '';
    empty.textContent = chartData && !loading ? noHistory : '';
    return;
  }
  canvas.hidden = false;
  empty.hidden = true;
  const series = data.series.map((s) => s.name).join(', ');
  const from = spanText(data.weeks[0], data.x);
  const to = spanText(data.weeks[data.weeks.length - 1], data.x);
  canvas.setAttribute('aria-label', `${PERIOD_ADJECTIVE[data.x]} chart: ${series}, ${from} to ${to}`);
  chart = new window.Chart(canvas, chartConfig(data));
  attachScrub(chart);
}

export async function setupChart(metaData) {
  meta = metaData;
  window.Chart.defaults.font.family = AXIS_FONT.family;
  try {
    chartData = await loadJSON('chart.json');
  } catch (error) {
    console.warn('Chart data could not be loaded.', error);
    chartData = {};
  }
  draw();
  onStateChange((s, changed) => {
    // A new place always redraws; a new topic or view only when it charts other data.
    if (changed.fips || chartKey() !== drawnKey) {
      draw();
    } else if (changed.view) {
      refreshScrub();   // the same chart, but the drag handle shows on some views only (chart-scrub.js)
    }
  });
}
