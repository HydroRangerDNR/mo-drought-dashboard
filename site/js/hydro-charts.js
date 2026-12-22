// Chart.js settings for the hydrographs in a site's pop-up (and, larger, in the Expand window). Every chart has a time
// axis with readable ticks, a hover tooltip with the time and the value in words, no Chart.js legend (each card has a
// one-line key in the page instead), and never draws a missing value.
import { momentText, centralMidnights, calendarText, monthStarts, monthLabel, dayText, dayOf, DAY } from './time.js';

export const COLORS = {
  line: '#1F5FA8',
  normal: 'rgba(65, 163, 90, 0.30)',
  wide: 'rgba(65, 163, 90, 0.13)',
  median: '#4C5868',
  forecast: '#7B3FA0',
  // The National Weather Service flood category colors (its yellow darkened a little so it shows on white).
  flood: { action: '#E5C700', minor: '#FF9900', moderate: '#FF0000', major: '#CC33FF' },
};
export const FLOOD_NAMES = { action: 'Action', minor: 'Minor flood', moderate: 'Moderate flood', major: 'Major flood' };

const FONT = { family: getComputedStyle(document.body).fontFamily, size: 11 };

// "1.48", "23.4", "1,250": about three significant digits.
export function valueText(v) {
  const size = Math.abs(v);
  const digits = size >= 100 ? 0 : size >= 10 ? 1 : 2;
  return v.toLocaleString('en-US', { maximumFractionDigits: digits });
}

// ------------------------------------------------------------------ building blocks
function lineSet(label, points, color, extra = {}) {
  return {
    label,
    data: points.map(([x, y]) => ({ x, y })),
    borderColor: color,
    backgroundColor: color,
    borderWidth: 1.6,
    pointRadius: 0,
    pointHoverRadius: 3,
    spanGaps: false,
    fill: false,
    ...extra,
  };
}

// A shaded band between two series: the lower edge is an invisible line, the upper one fills down to it.
function bandSets(label, low, high, color) {
  const edge = { borderWidth: 0, pointRadius: 0, pointHoverRadius: 0, spanGaps: false, isBand: true };
  return [
    { label: `${label} (low)`, data: low.map(([x, y]) => ({ x, y })), fill: false, borderColor: 'transparent', ...edge },
    { label, data: high.map(([x, y]) => ({ x, y })), fill: '-1', backgroundColor: color, borderColor: 'transparent', ...edge },
  ];
}

// Daily record -> [[ms, value or null], ...]. Values the axis cannot show (zero or less on a log axis) become null.
function dailyPoints(start, values, stepDays = 1, positiveOnly = false) {
  return (values || []).map((v, i) => {
    const ok = Number.isFinite(v) && (!positiveOnly || v > 0);
    return [dayOf(start, i, stepDays), ok ? v : null];
  });
}

function timeAxis(min, max, ticks, label) {
  return {
    type: 'linear',
    min,
    max,
    offset: false,
    grid: { display: false },
    border: { color: '#BDBDBD' },
    afterBuildTicks: (scale) => { scale.ticks = ticks.map((value) => ({ value })); },
    ticks: { autoSkip: true, autoSkipPadding: 8, maxRotation: 0, color: '#323232', font: FONT, callback: label },
  };
}

function valueAxis(extra = {}) {
  return {
    grid: { color: 'rgb(227, 231, 235)' },
    border: { display: false },
    ticks: { maxTicksLimit: 5, includeBounds: false, color: '#323232', font: FONT, callback: (v) => valueText(v) },
    ...extra,
  };
}

// Draws horizontal flood-stage lines with their names at the right edge of the plot. A name goes just above its line,
// or just below it when it would touch the name above.
const floodLines = {
  id: 'floodLines',
  afterDatasetsDraw(chart, args, options) {
    const { ctx, chartArea } = chart;
    const y = chart.scales.y;
    const shown = (options.lines || [])
      .map((line) => ({ ...line, py: Math.round(y.getPixelForValue(line.value)) + 0.5 }))
      .filter((line) => line.py >= chartArea.top && line.py <= chartArea.bottom)
      .sort((a, b) => a.py - b.py);
    let lastBottom = -Infinity;
    shown.forEach(({ py, color, text }) => {
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(chartArea.left, py);
      ctx.lineTo(chartArea.right, py);
      ctx.stroke();
      ctx.font = `600 10px ${FONT.family}`;
      ctx.textAlign = 'right';
      ctx.fillStyle = '#323232';
      const above = py - 12 >= lastBottom;
      ctx.textBaseline = above ? 'bottom' : 'top';
      ctx.fillText(text, chartArea.right - 2, above ? py - 1 : py + 2);
      lastBottom = above ? py : py + 13;
      ctx.restore();
    });
  },
};

function config(datasets, scales, tooltip, extraPlugins = {}) {
  return {
    type: 'line',
    data: { datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      parsing: false,
      normalized: true,
      layout: { padding: { top: 4, right: 6 } },
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      scales,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: 'rgba(255, 255, 255, 0.97)',
          borderColor: '#BFBFBF',
          borderWidth: 1,
          titleColor: '#151515',
          bodyColor: '#323232',
          titleFont: { ...FONT, size: 12, weight: '600' },
          bodyFont: { ...FONT, size: 12 },
          cornerRadius: 0,
          displayColors: false,
          // The main series (or, without one named, every line but the shaded bands), when it has a value then.
          filter: (item) => Number.isFinite(item.raw.y)
            && (tooltip.only === undefined ? !item.dataset.isBand : item.datasetIndex === tooltip.only),
          callbacks: { title: (items) => (items.length ? tooltip.title(items[0].raw.x) : ''), label: tooltip.label },
        },
        ...extraPlugins,
      },
    },
    plugins: [floodLines],
  };
}

// ------------------------------------------------------------------ the charts
// 15-minute readings of the last 7 days (streamflow or gage height). unitWords: "cubic feet per second" or "feet".
export function liveChart(points, unitWords) {
  const min = points[0][0];
  const max = points[points.length - 1][0];
  return config(
    [lineSet('Reading', points, COLORS.line)],
    { x: timeAxis(min, max, centralMidnights(min, max), (v) => dayText(v)), y: valueAxis() },
    { only: 0, title: (x) => momentText(x), label: (item) => `${valueText(item.raw.y)} ${unitWords}` },
  );
}

function yearSpan(min, max) {
  return { x: timeAxis(min, max, monthStarts(min, max, 2), (v) => monthLabel(v)) };
}

// Daily streamflow of the last 12 months with the normal ranges, on a logarithmic axis (flows span many powers of
// ten, as on USGS WaterWatch). Returns null when no day has a value the axis can show.
export function dailyFlowChart(daily) {
  const line = dailyPoints(daily.start, daily.values, 1, true);
  if (!line.some(([, v]) => v !== null)) {
    return null;
  }
  const band = (key) => dailyPoints(daily.start, daily[key], 1, true);
  const has = (keys) => keys.every((k) => band(k).some(([, v]) => v !== null));
  const hasBands = has(['p25', 'p75']);
  // The lighter 10th-90th band only when the record has both edges (many files have no 90th percentile).
  const hasWide = has(['p10', 'p90']);
  const datasets = [lineSet('Daily flow', line, COLORS.line, { order: 0 })];
  if (hasWide) {
    datasets.push(...bandSets('10th-90th percentile', band('p10'), band('p90'), COLORS.wide));
  }
  if (hasBands) {
    datasets.push(...bandSets('Normal range (25th-75th percentile)', band('p25'), band('p75'), COLORS.normal));
    datasets.push(lineSet('Median for the date', band('p50'), COLORS.median, { borderWidth: 1, borderDash: [4, 3] }));
  }
  const min = line[0][0];
  const max = line[line.length - 1][0] + DAY;
  // Labels at 1, 10, 100, ... (and at 2 and 5 too when the flows span less than three powers of ten).
  const shown = line.concat(...['p10', 'p90'].map(band)).map(([, v]) => v).filter((v) => v > 0);
  const decades = Math.log10(Math.max(...shown) / Math.min(...shown));
  const steps = decades > 3 ? [1] : [1, 2, 5];
  const logLabel = (v) => {
    const lead = v / 10 ** Math.floor(Math.log10(v) + 1e-9);
    return steps.some((step) => Math.abs(lead - step) < 1e-6) ? valueText(v) : null;
  };
  return {
    hasBands,
    hasWide,
    config: config(
      datasets,
      { ...yearSpan(min, max), y: valueAxis({ type: 'logarithmic', ticks: { color: '#323232', font: FONT, callback: logLabel } }) },
      { only: 0, title: (x) => calendarText(x), label: (item) => `${valueText(item.raw.y)} cubic feet per second` },
    ),
  };
}

// Daily water level of the last 12 months (depth below land surface, axis upside down so up means more water) with
// the normal range. Returns null when there is no value.
export function wellDailyChart(daily) {
  const line = dailyPoints(daily.start, daily.values);
  if (!line.some(([, v]) => v !== null)) {
    return null;
  }
  const band = (key) => dailyPoints(daily.start, daily[key]);
  const hasBands = ['p25', 'p75'].every((k) => band(k).some(([, v]) => v !== null));
  const datasets = [lineSet('Daily level', line, COLORS.line, { order: 0 })];
  if (hasBands) {
    datasets.push(...bandSets('Normal range (25th-75th percentile)', band('p25'), band('p75'), COLORS.normal));
    datasets.push(lineSet('Median for the date', band('p50'), COLORS.median, { borderWidth: 1, borderDash: [4, 3] }));
  }
  const min = line[0][0];
  const max = line[line.length - 1][0] + DAY;
  return {
    hasBands,
    config: config(
      datasets,
      { ...yearSpan(min, max), y: valueAxis({ reverse: true }) },
      { only: 0, title: (x) => calendarText(x), label: (item) => `${valueText(item.raw.y)} feet below land surface` },
    ),
  };
}

// Weekly water level of the long-term record, axis upside down. Returns null when there is no value.
export function wellLongtermChart(longterm) {
  const line = dailyPoints(longterm.start, longterm.values, longterm.step_days || 7);
  if (!line.some(([, v]) => v !== null)) {
    return null;
  }
  const min = line[0][0];
  const max = line[line.length - 1][0];
  const years = monthStarts(min, max, 12);
  return config(
    [lineSet('Weekly level', line, COLORS.line)],
    { x: timeAxis(min, max, years, (v) => String(new Date(v).getUTCFullYear())), y: valueAxis({ reverse: true }) },
    { only: 0, title: (x) => `Week of ${calendarText(x)}`, label: (item) => `${valueText(item.raw.y)} feet below land surface` },
  );
}

// NWS observed and forecast river stage with the flood stages. stages: {observed, forecast}; flood: {action, ...}.
// As on NWS hydrographs, the stage axis always reaches the lowest flood stage (action, or the next one when there is no
// action stage), so at least that line is drawn; higher stages are drawn too when they fit within that range plus 15%.
// Returns { config, offChart } (offChart: the flood stages above the top of the chart, e.g. ["Major flood 33 ft"]).
export function forecastChart(stages, flood) {
  const all = [...stages.observed, ...stages.forecast];
  const min = all[0][0];
  const max = all[all.length - 1][0];
  const values = all.map(([, v]) => v);
  const levels = Object.keys(FLOOD_NAMES)
    .filter((key) => Number.isFinite((flood || {})[key]))
    .map((key) => ({ key, value: flood[key], color: COLORS.flood[key], text: `${FLOOD_NAMES[key]} ${valueText(flood[key])} ft` }));
  const bottom = Math.min(...values);
  let top = Math.max(...values, ...(levels.length ? [levels[0].value] : []));
  const headroom = top + (top - bottom) * 0.15;
  levels.forEach((level) => {
    if (level.value <= headroom) top = Math.max(top, level.value);
  });
  const pad = Math.max((top - bottom) * 0.06, 0.2);
  const datasets = [lineSet('Observed', stages.observed, COLORS.line)];
  if (stages.forecast.length) {
    datasets.push(lineSet('Forecast', stages.forecast, COLORS.forecast, { borderDash: [5, 3] }));
  }
  const made = config(
    datasets,
    {
      x: timeAxis(min, max, centralMidnights(min, max), (v) => dayText(v)),
      y: valueAxis({ min: bottom - pad, max: top + pad }),
    },
    { title: (x) => momentText(x), label: (item) => `${item.dataset.label}: ${valueText(item.raw.y)} feet` },
    { floodLines: { lines: levels } },
  );
  return { config: made, offChart: levels.filter((l) => l.value > top + pad).map((l) => l.text) };
}

// ------------------------------------------------------------------ for feature modules
// January 1 every `step` years between min and max (ms), the step chosen so about eight labels at most fit.
function yearTicks(min, max) {
  const years = (max - min) / (365.25 * DAY);
  const step = [1, 2, 5, 10, 20, 50].find((s) => years / s <= 8) || 100;
  const out = [];
  for (let year = Math.ceil(new Date(min).getUTCFullYear() / step) * step; ; year += step) {
    const ms = Date.UTC(year, 0, 1);
    if (ms > max) return out;
    if (ms >= min) out.push(ms);
  }
}

// A line chart over time in the style of the hydrographs, for the pop-up cards of feature modules
// (features/README.md). Returns a Chart.js config, or null when no series has a value.
//   series:  [{ label, points: [[time in ms, value or null], ...], color, dash }] (the first is the main series)
//   bands:   [{ label, low: [[ms, value], ...], high: [[ms, value], ...], color }] shaded ranges, such as normal
//   lines:   [{ value, color, text }] level lines across the chart, such as flood stages or a full-pool level
//   unit:    words after a value in the tooltip ("feet", "acre-feet")
//   reverse: true turns the value axis upside down (depths); log: true for a logarithmic value axis
// The date axis labels days (up to 10 days), months (up to about two and a half years) or years.
export function timeSeriesChart({ series, bands = [], lines = [], unit = '', reverse = false, log = false }) {
  const all = series.flatMap((s) => s.points).filter(([, v]) => Number.isFinite(v));
  if (!all.length) {
    return null;
  }
  const times = series.flatMap((s) => s.points.map(([t]) => t));
  const min = Math.min(...times);
  const max = Math.max(...times);
  const span = max - min;
  let x;
  let title;
  if (span <= 10 * DAY) {
    x = timeAxis(min, max, centralMidnights(min, max), (v) => dayText(v));
    title = (t) => momentText(t);
  } else if (span <= 2.5 * 365.25 * DAY) {
    x = timeAxis(min, max, monthStarts(min, max, 2), (v) => monthLabel(v));
    title = (t) => calendarText(t);
  } else {
    x = timeAxis(min, max, yearTicks(min, max), (v) => String(new Date(v).getUTCFullYear()));
    title = (t) => calendarText(t);
  }
  const datasets = series.map((s, i) => lineSet(s.label, s.points.map(([t, v]) => [t, Number.isFinite(v) ? v : null]),
    s.color || COLORS.line, { order: i, ...(s.dash ? { borderDash: [5, 3] } : {}) }));
  bands.forEach((b) => datasets.push(...bandSets(b.label, b.low, b.high, b.color || COLORS.normal)));
  const values = all.map(([, v]) => v).concat(lines.map((l) => l.value));
  const y = log ? valueAxis({ type: 'logarithmic', reverse }) : valueAxis({ reverse });
  if (lines.length && !log) {
    const low = Math.min(...values);
    const high = Math.max(...values);
    const pad = Math.max((high - low) * 0.06, 0.2);
    Object.assign(y, { min: low - pad, max: high + pad });
  }
  const unitText = unit ? ` ${unit}` : '';
  return config(
    datasets,
    { x, y },
    {
      title,
      label: (item) => `${series.length > 1 ? `${item.dataset.label}: ` : ''}${valueText(item.raw.y)}${unitText}`,
    },
    { floodLines: { lines } },
  );
}
