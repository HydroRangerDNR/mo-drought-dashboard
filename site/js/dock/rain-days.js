// What the daily rain charts (r7.js and qpf.js) share: the map's rain classes, the words for a rain day, and the marks for
// amounts and dry days. A rain day runs from 6 AM to 6 AM Central standard time and is named after the day it starts,
// as in pipeline/features/g_rain.py.
import { DAY_MS, FONT_FAMILY, INK, INK2, dayNumber, isoOf, shortDay } from './tools.js';

export const WET = 0.01;           // inches in a day that count as rain: the map's first class with color
export const GOOD_RAIN = 0.25;     // inches in a day: a rain that helps
const CIRCLE_TOP = 10;             // px from the ground line to the top of a dry day's circle
export const EDGE = '#2F73B3';     // outline of the columns, so the palest class still shows on white

const LIMITS = [0.01, 0.25, 0.5, 1, 2];   // where the 7-day map's classes begin (K_BREAKS["r7"] in the pipeline)

// The map's class of an amount: [color, label].
export function rainClass(meta, inches) {
  return meta.view_classes.r7[LIMITS.filter((limit) => inches >= limit).length];
}

// "6 AM Dec 22" from a time (ms): 7 AM while daylight time is in force.
export function hourAndDay(ms) {
  const hour = new Date(ms).toLocaleTimeString('en-US', { timeZone: 'America/Chicago', hour: 'numeric' });
  return `${hour} ${shortDay(new Date(ms).toLocaleDateString('en-CA', { timeZone: 'America/Chicago' }))}`;
}

// The start of a rain day, 12:00 UTC of its date (ms).
export function startOf(iso) {
  return dayNumber(iso) * DAY_MS + DAY_MS / 2;
}

// "6 AM Dec 22 to 6 AM Dec 23".
export function daySpan(iso) {
  return `${hourAndDay(startOf(iso))} to ${hourAndDay(startOf(iso) + DAY_MS)}`;
}

export function weekday(iso) {
  return new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { timeZone: 'UTC', weekday: 'short' });
}

export function nextDay(iso) {
  return isoOf(dayNumber(iso) + 1);
}

// Small open circles on the ground line for days (x values) without rain, so a dry spell is a visible row of them.
export function dryMarks(xs) {
  return {
    id: 'dryDays',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      ctx.save();
      ctx.strokeStyle = INK2;
      ctx.fillStyle = '#FFFFFF';
      ctx.lineWidth = 1.2;
      xs.forEach((value) => {
        ctx.beginPath();
        ctx.arc(x.getPixelForValue(value), y.getPixelForValue(0) - 6, 3, 0, 2 * Math.PI);
        ctx.fill();
        ctx.stroke();
      });
      ctx.restore();
    },
  };
}

// Text just above columns: list of { x, y, text, strong } in axis values. The largest y is placed first; a label that
// would run into one already placed, or into a column or a dry day's circle beside it, is left out (the tooltip has every
// amount). columns: every day as { x, from, to, y }.
export function amountLabels(list, columns = []) {
  return {
    id: 'amounts',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top }, scales: { x, y } } = c;
      const placed = [];
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.fillStyle = INK;
      ctx.textBaseline = 'bottom';
      ctx.textAlign = 'center';
      [...list].sort((a, b) => b.y - a.y).forEach((label) => {
        const w = ctx.measureText(label.text).width;
        const at = Math.min(Math.max(x.getPixelForValue(label.x), left + w / 2), right - w / 2);
        const base = Math.max(y.getPixelForValue(label.y) - 3, top + 11);
        const box = [at - w / 2 - 2, at + w / 2 + 2, base - 11, base];
        const hits = (o) => box[0] < o[1] && box[1] > o[0] && box[2] < o[3] && box[3] > o[2];
        const walls = columns.filter((k) => k.x !== label.x)
          .map((k) => [x.getPixelForValue(k.from), x.getPixelForValue(k.to),
            Math.min(y.getPixelForValue(k.y), y.getPixelForValue(0) - CIRCLE_TOP), y.getPixelForValue(0)]);
        if (!placed.some(hits) && !walls.some(hits)) {
          placed.push(box);
          ctx.fillText(label.text, at, base);
        }
      });
      ctx.restore();
    },
  };
}
