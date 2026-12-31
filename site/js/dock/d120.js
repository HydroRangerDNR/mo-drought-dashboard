// Rain, last 120 days against normal: how did the shortfall (or lead) build? For a county, two lines climb from zero, the
// rain that fell and the rain that is normal, and the gap between them is filled in the map's colors, deeper as it grows.
// The widest gap, the gap now and the biggest rain days are labeled. Statewide has its own chart (d120-state.js), because
// an average hides counties far below and far above normal. Values: NWS daily rain and normals, the map's source
// (dock/d120.json, pipeline/features/g_rain.py); the gap now is the card's number.
import { chartConfig, timeScale, dayNumber, isoOf, plural, shortDay, fixed, FONT_FAMILY, INK, INK2, NAVY } from './tools.js';
import { EDGE, hourAndDay, startOf, runningTotals, gapFill, measure } from './rain-days.js';
import { buildState } from './d120-state.js';

export const files = ['dock/d120.json'];

const NEAR = 1;                         // inches: the map's middle class, "Within 1 in"
const CLOSED = 0.5;                     // inches between the widest gap and the gap now that are worth telling
const WIDE = 2;                         // inches: a gap worth naming after it has closed
const BIG_DAYS = 3;                     // how many of the biggest rain days are marked
const BIG_FROM = 0.5;                   // inches: and at least this much
const SAME = 0.1;                       // inches the sum of the days may differ from the map before the note says so

const amount = (inches) => `${fixed(Math.abs(inches), 1)} in`;
const cardAmount = (inches) => `${Number(Math.abs(inches).toFixed(2))} in`;     // as the card writes it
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

// The words on the chart: the widest gap above the lines, the biggest rain days (a thick step of the rain line, with its
// amount on the side of that line that is free), and the gap now to the right of the plot. Words that would touch a line
// are left out; the tooltip has every day.
function labels(totals, widest, big, now, lead, phone) {
  return {
    id: 'gapLabels',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top, bottom }, scales: { x, y } } = c;
      const px = (value) => x.getPixelForValue(value);
      const py = (value) => y.getPixelForValue(value);
      const between = (x0, x1) => totals.filter((t) => px(t.day) >= x0 - 8 && px(t.day) <= x1 + 8);
      const placed = [];     // [left, right, top, bottom] of the words so far
      const free = (box) => !placed.some((o) => box[0] < o[1] + 6 && box[1] > o[0] - 6 && box[2] < o[3] && box[3] > o[2]);
      ctx.save();
      ctx.fillStyle = INK;
      ctx.textBaseline = 'alphabetic';
      ctx.textAlign = 'left';
      ctx.font = `600 11px ${FONT_FAMILY}`;
      if (widest) {
        const at = px(widest.day);
        const text = `Widest gap ${amount(widest.gap)}, ${onDay(widest)}`;
        const w = ctx.measureText(text).width;
        const start = Math.max(at + 4 - w, left + 4);
        const base = Math.min(...between(start, start + w).map((t) => py(Math.max(t.rain, t.normal)))) - 6;
        if (base >= top + 9) {
          ctx.fillText(text, start, base);
          measure(ctx, at, py(widest.rain), py(widest.normal));
          placed.push([start, start + w, base - 11, base + 2]);
        }
      }
      [...big].sort((a, b) => b.fell - a.fell).forEach((t) => {
        const before = totals[totals.indexOf(t) - 1] || { rain: 0 };
        const date = shortDay(isoOf(t.day - 1));
        const text = phone ? `${date}: ${fixed(t.fell, 1)} in` : `${fixed(t.fell, 1)} in on ${date}`;
        const w = ctx.measureText(text).width;
        const above = t.rain > t.normal;
        const start = above ? Math.max(px(t.day) - 5 - w, left + 4) : px(t.day) + 5;
        const lines = between(start, start + w).map((o) => (above ? py(Math.max(o.rain, o.normal)) : py(Math.min(o.rain, o.normal))));
        const base = above ? Math.min(...lines) - 6 : Math.max(...lines) + 13;
        const box = [start, start + w, base - 11, base + 2];
        ctx.strokeStyle = EDGE;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(px(t.day - 1), py(before.rain));
        ctx.lineTo(px(t.day), py(t.rain));
        ctx.stroke();
        if (free(box) && start + w <= right && base <= bottom - 3 && base >= top + 9) {
          placed.push(box);
          ctx.fillText(text, start, base);
        }
      });
      const rainAt = py(now.rain);
      const normalAt = py(now.normal);
      measure(ctx, right + 6, rainAt, normalAt);
      ctx.textBaseline = 'middle';
      const near = Math.abs(now.gap) < 0.05;     // the card says "About normal" too
      const words = near ? ['About', 'normal'] : phone ? [cardAmount(now.gap), now.gap < 0 ? 'below' : 'above']
        : [`${lead} ${cardAmount(now.gap)}`, `${now.gap < 0 ? 'below' : 'above'} normal`];
      const middle = Math.min(Math.max((rainAt + normalAt) / 2, top + 7 * words.length), bottom - 7 * words.length);
      words.forEach((word, i) => ctx.fillText(word, right + 14, middle + 13.5 * (i - (words.length - 1) / 2)));
      ctx.restore();
    },
  };
}

export function build(place, [file]) {
  if (place.statewide) {
    return buildState(place, file);
  }
  const totals = file ? runningTotals(file, place.fips) : [];
  if (totals.length < 2) {
    return { title: `${place.name}: rain of the last 120 days against normal`, empty: 'No daily rain for this place yet.' };
  }
  const classes = place.meta.view_classes.d120;
  const first = dayNumber(file.days[0]);
  const now = totals[totals.length - 1];
  const low = totals.reduce((a, t) => (t.gap < a.gap ? t : a));
  const high = totals.reduce((a, t) => (t.gap > a.gap ? t : a));
  const widest = Math.abs(low.gap) >= Math.abs(high.gap) ? low : high;
  const big = [...totals].sort((a, b) => b.fell - a.fell).slice(0, BIG_DAYS).filter((t) => t.fell >= BIG_FROM);
  const missing = totals.filter((t) => t.fell === null).length;
  const apart = Math.abs(now.rain - now.normal - now.gap);
  const line = (key, style) => ({
    type: 'line',
    data: [{ x: first, y: 0 }, ...totals.map((t) => ({ x: t.day, y: t[key], t }))],
    pointRadius: 0,
    pointHoverRadius: 4,
    ...style,
  });
  return {
    title: titleOf(place.name, totals, low, high),
    note: missing ? `NWS rain. ${plural(missing, 'day')} without data ${missing === 1 ? 'is' : 'are'} left out`
      : apart > SAME ? `NWS rain. The days add up to within ${fixed(Math.ceil(apart * 10) / 10, 1)} in of the map` : 'NWS rain, as on the map',
    key: [{ color: NAVY, text: 'Rain that fell', mark: 'line' }, { color: INK2, text: 'Normal rain', mark: 'dash' },
      ...(big.length ? [{ color: EDGE, text: 'Biggest rain days', mark: 'line' }] : [])],
    summary: `Rain added up over ${totals.length} days to ${onDay(now)}: ${fixed(now.rain, 1)} in, normal ${fixed(now.normal, 1)} in. `
      + `Furthest ${widest.gap < 0 ? 'below' : 'above'} normal: ${amount(widest.gap)} on ${onDay(widest)}.`,
    table: { columns: ['to the morning of', 'rain that day, in', 'rain since the start, in', 'normal since the start, in'],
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
        max: Math.max(now.rain, now.normal) * 1.1,
        ticks: { stepSize: 5, callback: (v) => (v % 5 === 0 ? `${v} in` : '') },
      },
      tooltip: {
        filter: (item) => item.datasetIndex === 0 && Boolean(item.raw.t),
        callbacks: {
          title: (items) => (items.length ? `By ${hourAndDay(startOf(isoOf(items[0].raw.t.day)))}` : ''),
          label: ({ raw: { t } }) => [`${fixed(t.rain, 1)} in fell, normal is ${fixed(t.normal, 1)} in`,
            Math.abs(t.gap) < 0.05 ? 'About normal' : `${t === now ? cardAmount(t.gap) : amount(t.gap)} ${t.gap < 0 ? 'below' : 'above'} normal`,
            t.fell === null ? 'No data for the last 24 hours' : `In the last 24 hours: ${fixed(t.fell, 2)} in`],
        },
      },
      padding: { right: place.phone ? 56 : 104 },
      plugins: [
        gapFill([{ day: first, rain: 0, normal: 0, gap: totals[0].gap }, ...totals], 'rain', 'normal', classes),
        labels(totals, Math.abs(widest.gap) >= Math.max(NEAR, Math.abs(now.gap) + CLOSED) ? widest : null, big, now,
          totals.length === file.days.length ? 'Now' : `${onDay(now)}:`, place.phone),
      ],
    }),
  };
}
