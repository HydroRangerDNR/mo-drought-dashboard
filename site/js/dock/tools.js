// Shared pieces of the view charts in the bottom dock: fonts and colors, a Chart.js config with the site's look, and the
// small Chart.js plugins several charts draw with (bands, reference lines, pins, dividers). A chart that needs
// something only for itself keeps it in its own file.
import { DAY_MS, dayNumber, dateTicks, dateLabel, isMultiYear } from '../chart-time.js';
import { monthName, parseDay } from '../text.js';

export { DAY_MS, dayNumber };

export const INK = '#14263D';
export const INK2 = '#4C6076';
export const NAVY = '#1E3A62';
export const GRID = '#E3E7EB';
export const AXIS = '#BDBDBD';
export const FONT_FAMILY = getComputedStyle(document.body).fontFamily;
export const AXIS_FONT = { family: FONT_FAMILY, size: 11 };

// ------------------------------------------------------------------ words
// "Jan 5" and "Jan 5, 2027" from "2027-01-05".
export function shortDay(iso) {
  const d = parseDay(iso);
  return d ? `${monthName(d.month)} ${d.day}` : '';
}

// A day number back to "2027-01-05".
export function isoOf(day) {
  return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

export function plural(n, word, many = `${word}s`) {
  return `${n} ${n === 1 ? word : many}`;
}

// 1 -> "1st", 22 -> "22nd", 13 -> "13th".
export function ordinal(n) {
  const tens = n % 100;
  const end = tens > 10 && tens < 14 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th');
  return `${n}${end}`;
}

// 2.345 -> "2.35" with the given decimals; a true minus is written "-" as everywhere on the site.
export function fixed(value, decimals = 1) {
  return Number(value).toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

// Black or white, whichever reads better on a color (WCAG contrast).
export function textOn(hex) {
  const n = parseInt(hex.slice(1), 16);
  const lum = [n >> 16, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const l = 0.2126 * lum[0] + 0.7152 * lum[1] + 0.0722 * lum[2];
  return (l + 0.05) / 0.05 > 1.05 / (l + 0.05) ? INK : '#FFFFFF';
}

// ------------------------------------------------------------------ the config
// A Chart.js config in the site's look. Give the parts that are this chart's own:
//   type, datasets, labels (category axes), x and y (Chart.js scale options, merged over the site's), tooltip
//   (callbacks and options, merged over the site's), plugins (Chart.js plugins drawn with the chart), interaction,
//   padding ({ top, right, bottom, left } in px), options (anything else for Chart.js).
export function chartConfig({
  type = 'bar', datasets, labels, x = {}, y = {}, tooltip = {}, plugins = [], interaction, padding, options = {},
}) {
  const scale = (own, grid) => ({
    ...own,
    grid: { display: grid, color: GRID, drawTicks: false, ...(own.grid || {}) },
    border: { display: true, color: AXIS, ...(own.border || {}) },
    ticks: { color: INK2, font: AXIS_FONT, padding: 6, maxRotation: 0, autoSkip: false, ...(own.ticks || {}) },
  });
  return {
    type,
    data: { ...(labels ? { labels } : {}), datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 8, right: 6, bottom: 0, left: 4, ...(padding || {}) } },
      interaction: interaction || { mode: 'index', intersect: false },
      ...options,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: 'rgba(255, 255, 255, 0.98)',
          borderColor: '#BFBFBF',
          borderWidth: 1,
          titleColor: INK,
          bodyColor: INK,
          titleFont: { family: FONT_FAMILY, size: 12, weight: '600' },
          bodyFont: { family: FONT_FAMILY, size: 12 },
          cornerRadius: 4,
          boxPadding: 4,
          displayColors: false,
          ...tooltip,
        },
        ...(options.plugins || {}),
      },
      scales: { x: scale(x, false), y: scale(y, true) },
    },
    plugins,
  };
}

// The x scale of a chart over time, for points given as { x: dayNumber(iso), y }: month (or year) labels at the start
// of each month. first and last are day numbers.
export function timeScale(first, last) {
  const multiYear = isMultiYear(first, last);
  return {
    type: 'linear',
    min: first,
    max: last,
    offset: false,
    afterBuildTicks: (scale) => {
      scale.ticks = dateTicks(first, last, scale.width);
    },
    ticks: { callback: (value, index) => dateLabel(value, multiYear, index === 0) },
  };
}

// ------------------------------------------------------------------ plugins
// Colored bands behind the data, across the plot: list of { from, to, color, label } in the values of `axis` ('y' or
// 'x'). The label is for an x band: it is written at its top, when the band is wide enough.
export function bands(list, axis = 'y') {
  return {
    id: 'dockBands',
    beforeDatasetsDraw(c) {
      const { left, right, top, bottom } = c.chartArea;
      const scale = c.scales[axis];
      const ctx = c.ctx;
      const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
      ctx.save();
      ctx.font = `10.5px ${FONT_FAMILY}`;
      list.forEach((band) => {
        const a = scale.getPixelForValue(band.from);
        const b = scale.getPixelForValue(band.to);
        ctx.fillStyle = band.color;
        if (axis === 'y') {
          const y0 = clamp(Math.min(a, b), top, bottom);
          const y1 = clamp(Math.max(a, b), top, bottom);
          ctx.fillRect(left, y0, right - left, y1 - y0);
        } else {
          const x0 = clamp(Math.min(a, b), left, right);
          const x1 = clamp(Math.max(a, b), left, right);
          ctx.fillRect(x0, top, x1 - x0, bottom - top);
          if (band.label && ctx.measureText(band.label).width <= x1 - x0 - 6) {
            ctx.fillStyle = INK2;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'top';
            ctx.fillText(band.label, (x0 + x1) / 2, top + 3);
          }
        }
      });
      ctx.restore();
    },
  };
}

// A line across the plot at one value of the y axis, over the data: a chart's zero or "normal".
export function refLine({ value, color = INK2, width = 1.2 }) {
  return {
    id: `dockLine-${value}`,
    afterDatasetsDraw(c) {
      const { left, right, top, bottom } = c.chartArea;
      const y = Math.round(c.scales.y.getPixelForValue(value)) + 0.5;
      if (y < top - 1 || y > bottom + 1) {
        return;
      }
      const ctx = c.ctx;
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right, y);
      ctx.stroke();
      ctx.restore();
    },
  };
}

// Pins: a short navy stem with a label over one column or point ("Callaway: 14th driest"). list of { value (x-axis
// value or index), label }. Labels stay inside the plot. Leave padding.top of about 18 px for them.
export function pins(list) {
  return {
    id: 'dockPins',
    afterDatasetsDraw(c) {
      const { left, right, top } = c.chartArea;
      const ctx = c.ctx;
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textBaseline = 'bottom';
      list.forEach(({ value, label }) => {
        const x = c.scales.x.getPixelForValue(value);
        if (!(x >= left - 2 && x <= right + 2)) {
          return;
        }
        ctx.fillStyle = NAVY;
        ctx.beginPath();
        ctx.moveTo(x - 4, top - 6);
        ctx.lineTo(x + 4, top - 6);
        ctx.lineTo(x, top - 1);
        ctx.fill();
        const w = ctx.measureText(label).width;
        ctx.textAlign = 'left';
        ctx.fillText(label, Math.min(Math.max(x - w / 2, left), right - w), top - 7);
      });
      ctx.restore();
    },
  };
}
