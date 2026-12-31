// Rain, last 120 days against normal: how did the shortfall (or lead) build? Two lines climb from zero, the rain that
// fell and the rain that is normal, and the gap between them is filled in the map's colors, deeper as it grows. The
// widest gap, the gap now and the biggest rain days are labeled. Values: NWS daily rain and normals, the map's source
// (dock/d120.json, pipeline/features/g_rain.py); statewide the mean of the counties.
import { chartConfig, timeScale, dayNumber, isoOf, shortDay, fixed, FONT_FAMILY, INK, INK2, NAVY } from './tools.js';
import { EDGE, hourAndDay, startOf } from './rain-days.js';

export const files = ['dock/d120.json'];

const LIMITS = [-4, -2, -1, 1, 2, 4];   // where the map's classes begin (K_BREAKS["d120"] in the pipeline)
const NEAR = 1;                         // inches: the map's middle class, "Within 1 in"
const CLOSED = 0.5;                     // inches between the widest gap and the gap now that are worth telling
const WIDE = 2;                         // inches: a gap worth naming after it has closed
const BIG_DAYS = 3;                     // how many of the biggest rain days are marked
const BIG_FROM = 0.5;                   // inches: and at least this much

const classOf = (gap) => LIMITS.filter((limit) => gap >= limit).length;
const amount = (inches) => `${fixed(Math.abs(inches), 1)} in`;

// The running totals after each day, up to the first day without data: [{ day (number, the morning it ends), rain,
// normal, gap, fell }].
function runningTotals(days, rain, normal) {
  const totals = [];
  let fell = 0;
  let usual = 0;
  for (let i = 0; i < days.length && Number.isFinite(rain[i]) && Number.isFinite(normal[i]); i += 1) {
    fell += rain[i];
    usual += normal[i];
    totals.push({ day: dayNumber(days[i]) + 1, rain: fell, normal: usual, gap: fell - usual, fell: rain[i] });
  }
  return totals;
}

const onDay = (point) => shortDay(isoOf(point.day));

function titleOf(who, totals, low, high) {
  const now = totals[totals.length - 1].gap;
  if (now <= -NEAR) {
    return now - low.gap < CLOSED ? `${who}'s rain shortfall is near its widest of the last ${totals.length} days`
      : `${who} was furthest behind normal on ${onDay(low)} and has made up ${amount(now - low.gap)} since`;
  }
  if (now >= NEAR) {
    if (high.gap - now >= NEAR) {
      return `${who} is ahead of normal, but its lead has shrunk by ${amount(high.gap - now)} since ${onDay(high)}`;
    }
    const behind = totals.findLastIndex((t) => t.gap < 0);
    return behind < 0 ? `${who} has been ahead of normal rain for all ${totals.length} days`
      : `${who} has been ahead of normal rain since ${onDay(totals[behind + 1])}`;
  }
  if (low.gap <= -WIDE && -low.gap >= high.gap) {
    return `${who} is back near normal after falling ${amount(low.gap)} behind by ${onDay(low)}`;
  }
  return high.gap >= WIDE ? `${who} is back near normal after running ${amount(high.gap)} ahead by ${onDay(high)}`
    : `${who} has stayed within ${WIDE} in of normal rain for ${totals.length} days`;
}

// The gap between the lines, each stretch of days in the color the map gives such a gap.
function gapFill(totals, first, colors) {
  return {
    id: 'gapFill',
    beforeDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const points = [{ day: first, rain: 0, normal: 0, gap: totals[0].gap }, ...totals];
      const corner = (point, key) => ctx.lineTo(x.getPixelForValue(point.day), y.getPixelForValue(point[key]));
      ctx.save();
      for (let from = 0; from < points.length - 1;) {
        const cls = classOf(points[from + 1].gap);
        let to = from + 1;
        while (to < points.length - 1 && classOf(points[to + 1].gap) === cls) {
          to += 1;
        }
        const stretch = points.slice(from, to + 1);
        ctx.fillStyle = colors[cls][0];
        ctx.beginPath();
        stretch.forEach((point) => corner(point, 'rain'));
        stretch.reverse().forEach((point) => corner(point, 'normal'));
        ctx.fill();
        from = to;
      }
      ctx.restore();
    },
  };
}

// A measured gap at one day: a line from rain to normal with end ticks, edged in white to show on the dark fills.
function measure(ctx, px, y0, y1) {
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

// The words on the chart: the widest gap above the lines, the biggest rain days (a thick step) below them, and the gap
// now to the right of the plot. Words that would touch a line are left out; the tooltip has every day.
function labels(totals, widest, big, now, lead, phone) {
  return {
    id: 'gapLabels',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top, bottom }, scales: { x, y } } = c;
      const px = (value) => x.getPixelForValue(value);
      const py = (value) => y.getPixelForValue(value);
      const between = (x0, x1) => totals.filter((t) => px(t.day) >= x0 - 8 && px(t.day) <= x1 + 8);
      ctx.save();
      ctx.fillStyle = INK;
      ctx.textBaseline = 'alphabetic';
      ctx.font = `600 11px ${FONT_FAMILY}`;
      if (widest) {
        const at = px(widest.day);
        const text = `Widest gap ${amount(widest.gap)}, ${onDay(widest)}`;
        const w = ctx.measureText(text).width;
        const start = Math.max(at + 4 - w, left + 4);
        const base = Math.min(...between(start, start + w).map((t) => py(Math.max(t.rain, t.normal)))) - 6;
        if (base >= top + 9) {
          ctx.textAlign = 'left';
          ctx.fillText(text, start, base);
          measure(ctx, at, py(widest.rain), py(widest.normal));
        }
      }
      let free = -Infinity;     // where the last label below the lines ends
      big.forEach((t) => {
        const before = totals[totals.indexOf(t) - 1] || { rain: 0 };
        ctx.strokeStyle = EDGE;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(px(t.day - 1), py(before.rain));
        ctx.lineTo(px(t.day), py(t.rain));
        ctx.stroke();
        const text = `${fixed(t.fell, 1)} in${phone ? '' : ` on ${shortDay(isoOf(t.day - 1))}`}`;
        const start = px(t.day) + 5;
        const end = start + ctx.measureText(text).width;
        const base = Math.max(...between(start, end).map((o) => py(Math.min(o.rain, o.normal)))) + 13;
        if (start > free && end <= right && base <= bottom - 3) {
          ctx.textAlign = 'left';
          ctx.fillText(text, start, base);
          free = end + 6;
        }
      });
      const rainAt = py(now.rain);
      const normalAt = py(now.normal);
      measure(ctx, right + 6, rainAt, normalAt);
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      const near = Math.abs(now.gap) < 0.05;
      const words = near ? ['At normal'] : phone ? [amount(now.gap), now.gap < 0 ? 'below' : 'above']
        : [`${lead} ${amount(now.gap)}`, `${now.gap < 0 ? 'below' : 'above'} normal`];
      const middle = Math.min(Math.max((rainAt + normalAt) / 2, top + 7 * words.length), bottom - 7 * words.length);
      words.forEach((word, i) => ctx.fillText(word, right + 14, middle + 13.5 * (i - (words.length - 1) / 2)));
      ctx.restore();
    },
  };
}

export function build(place, [file]) {
  const totals = file && file.rain[place.fips] ? runningTotals(file.days, file.rain[place.fips], file.normal[place.fips]) : [];
  if (totals.length < 2) {
    return { title: `${place.name}: rain of the last 120 days against normal`, empty: 'No daily rain for this place yet.' };
  }
  const classes = place.meta.view_classes.d120;
  const first = dayNumber(file.days[0]);
  const now = totals[totals.length - 1];
  const low = totals.reduce((a, t) => (t.gap < a.gap ? t : a));
  const high = totals.reduce((a, t) => (t.gap > a.gap ? t : a));
  const widest = Math.abs(low.gap) >= Math.abs(high.gap) ? low : high;
  const big = [...totals].sort((a, b) => b.fell - a.fell).slice(0, BIG_DAYS).filter((t) => t.fell >= BIG_FROM)
    .sort((a, b) => a.day - b.day);
  const line = (key, style) => ({
    type: 'line',
    data: [{ x: first, y: 0 }, ...totals.map((t) => ({ x: t.day, y: t[key], t }))],
    pointRadius: 0,
    pointHoverRadius: 4,
    ...style,
  });
  const top = Math.max(now.rain, now.normal);
  return {
    title: titleOf(place.name, totals, low, high),
    note: 'NWS daily rain added up, as on the map. Fill: the gap, in the map\'s colors',
    key: [{ color: NAVY, text: 'Rain that fell', mark: 'line' }, { color: INK2, text: 'Normal rain', mark: 'dash' }],
    summary: `Rain added up over ${totals.length} days to ${onDay(now)}: ${fixed(now.rain, 1)} in, normal ${fixed(now.normal, 1)} in. `
      + `Furthest ${low.gap < 0 ? `below normal: ${amount(low.gap)} on ${onDay(low)}` : `above normal: ${amount(high.gap)} on ${onDay(high)}`}.`,
    table: { columns: ['to 6 AM on', 'rain that day, in', 'rain since the start, in', 'normal since the start, in'],
      rows: totals.map((t) => [isoOf(t.day), t.fell, Number(t.rain.toFixed(2)), Number(t.normal.toFixed(2))]) },
    config: chartConfig({
      type: 'line',
      datasets: [
        line('rain', { borderColor: NAVY, backgroundColor: NAVY, borderWidth: 2.2 }),
        line('normal', { borderColor: INK2, backgroundColor: INK2, borderWidth: 1.6, borderDash: [5, 3] }),
      ],
      x: timeScale(first, now.day),
      y: {
        min: 0,
        max: top * 1.1,
        ticks: { stepSize: 5, callback: (v) => (v % 5 === 0 ? `${v} in` : '') },
      },
      tooltip: {
        filter: (item) => item.datasetIndex === 0 && Boolean(item.raw.t),
        callbacks: {
          title: (items) => (items.length ? `By ${hourAndDay(startOf(isoOf(items[0].raw.t.day)))}` : ''),
          label: ({ raw: { t } }) => [`${fixed(t.rain, 1)} in fell, normal is ${fixed(t.normal, 1)} in`,
            Math.abs(t.gap) < 0.05 ? 'At normal' : `${amount(t.gap)} ${t.gap < 0 ? 'below' : 'above'} normal`,
            `In the last 24 hours: ${fixed(t.fell, 2)} in`],
        },
      },
      padding: { right: place.phone ? 52 : 104 },
      plugins: [
        gapFill(totals, first, classes),
        labels(totals, Math.abs(widest.gap) >= Math.max(NEAR, Math.abs(now.gap) + CLOSED) ? widest : null, big, now,
          totals.length === file.days.length ? 'Now' : `${onDay(now)}:`, place.phone),
      ],
    }),
  };
}
