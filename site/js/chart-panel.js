// The weekly chart in the right rail (Chart.js). Like the Dashboards serial chart it replaces: stacked bars, one color
// per series, no legend, about five value ticks, month labels on the date axis ("2026" at January, then "Mar", "May",
// ...), a tooltip with the series, week and value, and a vertical cursor line. The Outlook topic charts the Drought
// data (meta.chart_topic_data). A place with no values at all shows the "no history" sentence instead of empty axes.
import { state, onStateChange } from './state.js';
import { dayText, parseDay, monthName, numberText } from './text.js';
import { loadJSON } from './data.js';

let meta = null;
let chartData = null;
let chart = null;

const AXIS_FONT = { family: getComputedStyle(document.body).fontFamily, size: 11 };

// The chart data of the current place and topic: {weeks, series: [{name, color, values}]}, or null when there is
// nothing to draw.
export function currentChartSeries() {
  if (!chartData) {
    return null;
  }
  const topicData = chartData[(meta.chart_topic_data || {})[state.topic] || state.topic];
  if (!topicData) {
    return null;
  }
  const place = (topicData.places || {})[state.fips];
  if (!place) {
    return null;
  }
  // One value (or null) per week for every series, also for a series the place has no rows for.
  const series = topicData.series.map((s) => {
    const values = place[s.name] || [];
    return {
      name: s.name,
      color: s.color,
      values: topicData.weeks.map((week, i) => (Number.isFinite(values[i]) ? values[i] : null)),
    };
  });
  const hasValues = series.some((s) => s.values.some((v) => v !== null));
  return hasValues ? { weeks: topicData.weeks, series } : null;
}

// A "nice" step (1, 2 or 5 times a power of ten) of at least a sixth of the range, so the axis shows about five labels
// (0, 20, 40, 60, 80 for the Drought Monitor shares; 0, -1, ... -4 feet for groundwater), as the Dashboards chart did.
function niceStep(range) {
  const rough = range / 6;
  const power = 10 ** Math.floor(Math.log10(rough));
  const steps = [1, 2, 5, 10].map((m) => m * power);
  return steps.find((s) => s >= rough) || 10 * power;
}

// The highest stack (sum of the positive values) and the lowest one, over all weeks.
function valueRange(series, weekCount) {
  let low = 0;
  let high = 0;
  for (let i = 0; i < weekCount; i += 1) {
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
  return { low, high: high === low ? low + 1 : high };
}

// The date axis counts days. A bar covers its week, from the week's date to 7 days later, as on the Dashboards date
// axis, so month labels sit at the true start of each month.
const DAY_MS = 24 * 60 * 60 * 1000;

function dayNumber(isoDay) {
  const d = parseDay(isoDay);
  return d ? Date.UTC(d.year, d.month, d.day) / DAY_MS : NaN;
}

// Ticks at the first day of every other month (Jan, Mar, May, ...) between first and last (day numbers).
function monthTicks(first, last) {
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
    if (month % 2 === 0) {
      ticks.push({ value: day });
    }
    month += 1;
  }
}

// "2026" at January, the short month name elsewhere.
function monthLabel(day) {
  const date = new Date(day * DAY_MS);
  return date.getUTCMonth() === 0 ? String(date.getUTCFullYear()) : monthName(date.getUTCMonth());
}

// Draws a thin vertical line at the week under the pointer (the Dashboards chart's cursor line).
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

function chartConfig(data) {
  const days = data.weeks.map(dayNumber);
  const first = days[0];
  const last = days[days.length - 1] + 7;
  const { low, high } = valueRange(data.series, data.weeks.length);
  const step = niceStep(high - low);
  return {
    type: 'bar',
    data: {
      datasets: data.series.map((s) => ({
        label: s.name,
        // Each bar sits in the middle of its week.
        data: s.values.map((v, i) => ({ x: days[i] + 3.5, y: v })),
        backgroundColor: s.color,
        borderWidth: 0,
        barPercentage: 1,
        categoryPercentage: 0.92,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 250 },
      layout: { padding: { top: 21, right: 4, bottom: 10, left: 9 } },
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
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
          // Leave out series with no value that week, so the tooltip never shows an empty number.
          filter: (item) => Number.isFinite(item.raw.y),
          callbacks: {
            title: (items) => (items.length ? `Week of ${dayText(data.weeks[items[0].dataIndex])}` : ''),
            label: (item) => `${item.dataset.label}: ${numberText(item.raw.y)}`,
          },
        },
      },
      scales: {
        x: {
          type: 'linear',
          stacked: true,
          min: first,
          max: last,
          // The weeks already fill the axis from the first week's start to the last week's end; no extra margins.
          offset: false,
          grid: { display: false, drawTicks: false },
          border: { display: true, color: '#BDBDBD' },
          afterBuildTicks: (scale) => {
            scale.ticks = monthTicks(first, last);
          },
          ticks: {
            autoSkip: false,
            maxRotation: 0,
            padding: 6,
            color: '#323232',
            font: AXIS_FONT,
            callback: (value) => monthLabel(value),
          },
        },
        y: {
          stacked: true,
          min: low,
          max: high,
          grid: { color: 'rgb(227, 231, 235)', drawTicks: false },
          border: { display: true, color: '#BDBDBD' },
          ticks: {
            stepSize: step,
            // Show every step; the steps were chosen so the labels fit.
            autoSkip: false,
            includeBounds: false,
            padding: 4,
            color: '#323232',
            font: AXIS_FONT,
            callback: (value) => numberText(value),
          },
        },
      },
    },
    plugins: [cursorLine],
  };
}

function draw() {
  const canvas = document.getElementById('chart');
  const empty = document.getElementById('chart-empty');
  const data = currentChartSeries();
  if (chart) {
    chart.destroy();
    chart = null;
  }
  if (!data) {
    canvas.hidden = true;
    empty.hidden = false;
    empty.textContent = chartData ? (meta.no_data || {}).chart || '' : '';
    return;
  }
  canvas.hidden = false;
  empty.hidden = true;
  const series = data.series.map((s) => s.name).join(', ');
  canvas.setAttribute('aria-label', `Weekly chart: ${series}, ${dayText(data.weeks[0])} to ${dayText(data.weeks[data.weeks.length - 1])}`);
  chart = new window.Chart(canvas, chartConfig(data));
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
    if (changed.fips || changed.topic) {
      draw();
    }
  });
}
