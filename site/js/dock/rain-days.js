// What the rain charts share: the map's rain classes, the words for a rain day, the marks for amounts and dry days, and
// the running totals of the 120-day charts. A rain day runs from 6 AM to 6 AM Central standard time (7 AM to 7 AM while
// daylight time is in force) and is named after the day it starts, as in pipeline/features/g_rain.py.
import { DAY_MS, FONT_FAMILY, INK, INK2, NAVY, dayNumber, shortDay } from './tools.js';

export const WET = 0.01;           // inches in a day that count as rain: the map's first class with color
export const GOOD_RAIN = 0.25;     // inches in a day: a rain that helps
export const CIRCLE_TOP = 10;      // px from the ground line to the top of a dry day's circle
export const EDGE = '#2F73B3';     // outline of the columns, so the palest class still shows on white

const LIMITS = [0.01, 0.25, 0.5, 1, 2];        // where the 7-day map's classes begin (K_BREAKS["r7"] in the pipeline)
const GAP_LIMITS = [-4, -2, -1, 1, 2, 4];      // and those of the 120-day map (K_BREAKS["d120"])
const AXIS_PX = 32;                            // px of a chart's height above and below its plot
const MOST_HOLES = 10;                         // days without data in 120 that the running totals can do without

// The map's class of an amount: [color, label].
export function rainClass(meta, inches) {
  return meta.view_classes.r7[LIMITS.filter((limit) => inches >= limit).length];
}

// The map's class of a gap between rain and normal, an index into its classes.
export function gapClass(gap) {
  return GAP_LIMITS.filter((limit) => gap >= limit).length;
}

// About how many px high the plot of a chart is before it is drawn, to leave room for words in it.
export function plotHeight(place) {
  return Math.max(place.height - AXIS_PX, 40);
}

// "6 AM" from a time (ms); the same moment in UTC is 7 AM while daylight time is in force.
export function hourOf(ms) {
  return new Date(ms).toLocaleTimeString('en-US', { timeZone: 'America/Chicago', hour: 'numeric' }).replace(/\s/, ' ');
}

// "6 AM Dec 22".
export function hourAndDay(ms) {
  return `${hourOf(ms)} ${shortDay(new Date(ms).toLocaleDateString('en-CA', { timeZone: 'America/Chicago' }))}`;
}

// The start of a rain day, 12:00 UTC of its date (ms).
export function startOf(iso) {
  return dayNumber(iso) * DAY_MS + DAY_MS / 2;
}

// "6 AM Dec 22 to 6 AM Dec 23".
export function daySpan(iso) {
  return `${hourAndDay(startOf(iso))} to ${hourAndDay(startOf(iso) + DAY_MS)}`;
}

// Rain and normal rain added up day by day (dock/d120.json): [{ day (number, the morning it ends), rain, normal, gap,
// fell (null when unknown) }] to the last day with data. A day without data adds neither rain nor normal. The newest gap
// is the card's own number, which can differ a little from the sum of the days. Empty when too many days are missing.
export function runningTotals(file, fips) {
  const { days, normal } = file;
  const rain = file.rain[fips] || [];
  const last = rain.findLastIndex(Number.isFinite);
  const totals = [];
  let fell = 0;
  let usual = 0;
  for (let i = 0; i <= last; i += 1) {
    const known = Number.isFinite(rain[i]) && Number.isFinite(normal[fips][i]);
    fell += known ? rain[i] : 0;
    usual += known ? normal[fips][i] : 0;
    totals.push({ day: dayNumber(days[i]) + 1, rain: fell, normal: usual, gap: fell - usual, fell: known ? rain[i] : null });
  }
  if (totals.filter((t) => t.fell !== null).length < days.length - MOST_HOLES || !totals.length) {
    return [];
  }
  if (last === days.length - 1 && Number.isFinite(file.cards[fips])) {
    totals[last].gap = file.cards[fips];
  }
  return totals;
}

// The space between two lines, each stretch of days in the color the 120-day map gives such a gap. points: [{ day, gap,
// ... }] with the two lines' values under the names top and base.
export function gapFill(points, top, base, colors) {
  return {
    id: `gapFill-${top}`,
    beforeDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const corner = (point, key) => ctx.lineTo(x.getPixelForValue(point.day), y.getPixelForValue(point[key]));
      ctx.save();
      for (let from = 0; from < points.length - 1;) {
        const cls = gapClass(points[from + 1].gap);
        let to = from + 1;
        while (to < points.length - 1 && gapClass(points[to + 1].gap) === cls) {
          to += 1;
        }
        const stretch = points.slice(from, to + 1);
        ctx.fillStyle = colors[cls][0];
        ctx.beginPath();
        stretch.forEach((point) => corner(point, top));
        stretch.reverse().forEach((point) => corner(point, base));
        ctx.fill();
        from = to;
      }
      ctx.restore();
    },
  };
}

// A measured gap at one day: a line between two heights with end ticks, edged in white to show on the dark fills.
export function measure(ctx, px, y0, y1) {
  ctx.beginPath();
  ctx.moveTo(px, y0);
  ctx.lineTo(px, y1);
  [y0, y1].forEach((end) => {
    ctx.moveTo(px - 3, end);
    ctx.lineTo(px + 3, end);
  });
  [['#FFFFFF', 3.4], [NAVY, 1.4]].forEach(([color, width]) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke();
  });
}

export function weekday(iso) {
  return new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { timeZone: 'UTC', weekday: 'short' });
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

// A question mark on the ground line for hours (x values) without an amount: neither rain nor a dry day.
export function unknownMarks(xs) {
  return {
    id: 'unknownDays',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      ctx.save();
      ctx.font = `600 12px ${FONT_FAMILY}`;
      ctx.fillStyle = INK2;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      xs.forEach((value) => ctx.fillText('?', x.getPixelForValue(value), y.getPixelForValue(0) - 1));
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
