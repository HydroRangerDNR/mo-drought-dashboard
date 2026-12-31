// How rare is this: today against every month since 1895. The whole record as one filled profile, tan below normal and
// green above, with a dashed line across at the latest value. The dry spells that got as dry as now (the wet ones that got
// as wet, where it is wet now) are dark, whole, so the reader sees at once how many there were, and which: the deepest
// droughts carry their years. The right card ranks the same month of each year; this is everything between.
// Values: charts/rare_palmer.json (pipeline/features/f_rare.py). The spells, their count and the droughts' years:
// dock/rare.json (g_palmer.py). Statewide is NOAA's own index for the state, as in this view's headline.
import { chartConfig, fixed, INK, INK2, AXIS_FONT, FONT_FAMILY } from './tools.js';
import { monthName } from '../text.js';

export const files = ['charts/rare_palmer.json', 'dock/rare.json'];

const SERIES = 'Palmer index';
// From the view's map classes (meta.view_classes.rare): driest 5%, 20th-30th percent, wetter than 70th.
const [DARK, TAN, GREEN] = [0, 3, 5];
const DEEP_GREEN = 6;      // "wet" in the Palmer index view's classes
const NAMES_PX = 16;       // the row of drought names at the foot of the plot
const SCALE_WORDS = { 4: 'Wet +4', 0: 'Normal 0', '-4': 'Extremely dry -4' };
const SHORT_WORDS = { 4: 'Wet', 0: 'Normal', '-4': 'Dry' };

const signed = (v) => `${v < 0 ? '' : '+'}${fixed(v, 2)}`;

const label = (iso) => `${monthName(Number(iso.slice(5, 7)) - 1)} ${iso.slice(0, 4)}`;

function titleOf(who, { side, droughts, earlier, every }) {
  if (side === 'near') {
    return droughts.length ? `${who} is near normal now; its deepest drought since 1895 was ${droughts[0].years}`
      : `${who} is near normal now`;
  }
  if (!earlier) {
    return `${who} gets this ${side} about ${every > 1 ? `once every ${every} years` : 'once a year'}`;
  }
  if (!earlier.length) {
    return `No earlier ${side} spell since 1895 got this ${side} in ${who}`;
  }
  const times = ['once', 'twice'][earlier.length - 1] || `${earlier.length} times`;
  return `${who} was this ${side} only ${times} before since 1895${earlier.length === 1 ? `, in ${earlier[0]}` : ''}`;
}

// The latest value as a dashed line across the record, named in the margin at its right end.
function nowLine(value, phone) {
  return {
    id: 'rareNow',
    afterDatasetsDraw(c) {
      const { left, right } = c.chartArea;
      const { ctx } = c;
      const y = Math.round(c.scales.y.getPixelForValue(value)) + 0.5;
      ctx.save();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 1.2;
      ctx.setLineDash([5, 4]);
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(right + 4, y);
      ctx.stroke();
      ctx.fillStyle = INK;
      ctx.font = `700 12px ${FONT_FAMILY}`;
      ctx.textBaseline = 'middle';
      if (phone) {
        ctx.fillText('Now', right + 6, y - 7);
        ctx.fillText(signed(value), right + 6, y + 7);
      } else {
        ctx.fillText(`Now ${signed(value)}`, right + 8, y);
      }
      ctx.restore();
    },
  };
}

// The years of each drought in one row at the foot of the plot, under its lowest month and joined to it by a thin line;
// deepest first, and a name that would run into another is left out. marked(drought): it is one of the dark ones.
// short: "1953-57" for a narrow screen.
function droughtNames(droughts, indexOf, marked, short) {
  return {
    id: 'rareNames',
    beforeDatasetsDraw(c) {
      const { left, right, bottom } = c.chartArea;
      const { ctx } = c;
      const placed = [];
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      ctx.strokeStyle = '#8A97A5';
      ctx.fillStyle = INK2;
      ctx.lineWidth = 1;
      droughts.forEach((drought) => {
        ctx.font = `${marked(drought) ? 700 : 400} 11px ${FONT_FAMILY}`;
        const name = short ? drought.years.replace(/^(\d\d)(\d\d)-\1/, '$1$2-') : drought.years;
        const w = ctx.measureText(name).width;
        const at = c.scales.x.getPixelForValue(indexOf(drought.low_month));
        const x = Math.min(Math.max(at, left + w / 2 + 2), right - w / 2);
        if (placed.some((p) => Math.abs(p.x - x) < (p.w + w) / 2 + 5)) {
          return;
        }
        placed.push({ x, w });
        ctx.fillText(name, x, bottom - 1);
        ctx.beginPath();
        ctx.moveTo(Math.round(at) + 0.5, c.scales.y.getPixelForValue(drought.low));
        ctx.lineTo(Math.round(at) + 0.5, bottom - NAMES_PX + 2);
        ctx.stroke();
      });
      ctx.restore();
    },
  };
}

export function build(place, [record, about]) {
  const who = place.statewide ? 'Missouri' : place.name;
  const values = record && ((record.places || {})[place.fips] || {})[SERIES];
  const facts = about && about.places[place.fips];
  if (!values || !facts) {
    return { title: `${who}: Palmer index since 1895`, empty: 'No long Palmer record for this place yet.' };
  }
  const months = record.weeks;
  const seen = values.filter(Number.isFinite);
  const low = Math.min(...seen);
  const high = Math.max(...seen);
  const { rare, pdsi } = place.meta.view_classes;
  const wet = facts.side === 'wet';
  const beyond = wet ? pdsi[DEEP_GREEN][0] : rare[DARK][0];
  const words = place.phone ? SHORT_WORDS : SCALE_WORDS;
  const droughts = facts.droughts.filter((d) => !d.now);
  const droughtAt = (iso) => facts.droughts.find((d) => iso.slice(0, 7) >= d.from && iso.slice(0, 7) <= d.to);
  const points = values.map((y, x) => ({ x, y: Number.isFinite(y) ? y : null }));
  // The dark spells: their months, closed at 0 on both sides so a spell of a single month still has a shape.
  const dark = months.map((m, x) => ({ x, y: null }));
  facts.spells.forEach(([a, b]) => {
    for (let i = a; i <= b; i += 1) {
      dark[i].y = values[i];
    }
    [a - 1, b + 1].filter((i) => dark[i] && dark[i].y === null).forEach((i) => { dark[i].y = 0; });
  });
  const isDark = (d) => facts.spells.some(([a, b]) => months[a].slice(0, 7) <= d.to && months[b].slice(0, 7) >= d.from);
  const area = { borderWidth: 0, pointRadius: 0, pointHoverRadius: 0 };
  const dot = { pointHoverRadius: 3.5, pointHoverBackgroundColor: INK, pointHoverBorderWidth: 0 };   // the month pointed at
  const darkWords = place.phone ? { dry: 'Got this dry', wet: 'Got this wet', near: 'Got very dry' }
    : { dry: 'Dry spells that got this dry', wet: 'Wet spells that got this wet', near: 'Dry spells that got very dry (-3 or lower)' };
  const average = place.statewide && Number.isFinite(about.average)
    ? `; the Palmer index view averages counties (${signed(about.average)})` : '';
  return {
    title: titleOf(who, facts),
    note: place.statewide ? `NOAA's statewide index${average}` : 'Palmer index, by month (NOAA)',
    key: [{ color: beyond, text: darkWords[facts.side] }, { color: rare[TAN][0], text: 'Drier than normal' },
      { color: rare[GREEN][0], text: 'Wetter than normal' }],
    summary: `The Palmer index every month from ${label(months[0])} to ${label(months[months.length - 1])}. Lowest `
      + `${signed(low)} in ${label(months[values.indexOf(low)])}, highest ${signed(high)} in `
      + `${label(months[values.indexOf(high)])}, latest ${signed(facts.value)}.`
      + (droughts.length ? ` Deepest droughts: ${droughts.slice(0, 5).map((d) => d.years).join(', ')}.` : ''),
    table: { columns: ['month', SERIES], rows: months.map((m, i) => [m.slice(0, 7), values[i]]) },
    config: chartConfig({
      type: 'line',
      datasets: [
        { ...area, data: dark, fill: { target: 'origin', above: beyond, below: beyond } },
        { ...area, ...dot, data: points, fill: { target: 'origin', above: rare[GREEN][0], below: rare[TAN][0] } },
      ],
      padding: { right: place.phone ? 40 : 76 },
      x: {
        type: 'linear',
        min: 0,
        max: months.length - 1,
        afterBuildTicks: (scale) => {
          const step = scale.width / (months.length / 120) >= 44 ? 10 : 20;      // years between labels
          scale.ticks = [...months.keys()].filter((i) => months[i].slice(5, 7) === '01' && Number(months[i].slice(0, 4)) % step === 0)
            .map((value) => ({ value }));
        },
        ticks: { callback: (i) => months[i].slice(0, 4) },
      },
      y: {
        min: low,
        max: high,
        afterBuildTicks: (scale) => {
          // room for the names under the deepest droughts, from the height the plot has now
          scale.min = low - ((high - low) * NAMES_PX) / Math.max(20, scale.height - NAMES_PX);
          scale.ticks = [-4, 0, 4].filter((v) => v <= scale.max).map((value) => ({ value }));
        },
        // a low dock (a short laptop window) sets the scale's words 11 px apart: a size smaller there, so they never touch
        ticks: { callback: (v) => words[v], font: ({ chart }) => ({ ...AXIS_FONT, size: chart.height < 95 ? 10 : 11 }) },
      },
      tooltip: {
        filter: (item) => item.datasetIndex === 1 && Number.isFinite(item.raw.y),
        callbacks: {
          title: (items) => (items.length ? label(months[items[0].raw.x]) : ''),
          label: ({ raw }) => {
            const drought = droughtAt(months[raw.x]);
            const side = raw.y < 0 ? ', drier than normal' : raw.y > 0 ? ', wetter than normal' : ', normal';
            return [`${SERIES} ${signed(raw.y)}${side}`, drought ? `Drought of ${drought.years}` : ''];
          },
        },
      },
      plugins: [droughtNames(droughts, (month) => months.indexOf(`${month}-01`), isDark, place.phone),
        nowLine(facts.value, place.phone)],
    }),
  };
}
