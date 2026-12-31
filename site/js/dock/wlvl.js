// Well level against normal for the date: how far off is each well?
// Statewide: every ranked well is a stem that hangs from, or rises above, its own normal level (the zero line), from the
// farthest below to the farthest above, in the map's colors. A few wells are more than 100 feet off and most are
// within 10, so the feet are drawn on a square-root scale: every stem keeps its true order and its own number, and the
// ticks say the feet. Values: dock/wlvl.json (pipeline/features/g_wells.py), the map's own wells.
// County: the last 12 months of its featured well, depth to water against the normal range of each date
// (dock/wells/<fips>.json). A county without a well keeps the statewide chart, with the nearest well marked.
import { chartConfig, timeScale, refLine, dayNumber, shortDay, isoOf, fixed, plural, INK, INK2, NAVY, FONT_FAMILY } from './tools.js';

const FAR = 20;                        // feet below normal counted in the title
const TICKS = [-150, -50, -10, 0, 10, 50, 150];
const LOW_TICKS = [-50, 0, 50, 150];   // on a low screen, where the labels near zero would touch
const WATER = '#1F5FA8';
const WATER_BODY = 'rgba(31, 95, 168, 0.16)';
const RANGE = '#DDE3E8';

export function files(place) {
  return place.statewide ? ['dock/wlvl.json'] : ['dock/wlvl.json', `dock/wells/${place.fips}.json`];
}

export function build(place, [state, own]) {
  if (own && own.well) {
    return countyChart(place, own);
  }
  if (!state || !state.wells.length) {
    return { title: 'Well levels against normal', empty: 'Groundwater levels are not available today.' };
  }
  return stemChart(place, state, own);
}

// ------------------------------------------------------------------ statewide: a stem per well
const drawn = (ft) => Math.sign(ft) * Math.sqrt(Math.abs(ft));
const feet = (ft) => `${fixed(Math.abs(ft), Math.abs(ft) >= 99.5 ? 0 : 1)} feet`;
const against = (ft) => (Math.abs(ft) < 0.05 ? 'at normal' : `${feet(ft)} ${ft < 0 ? 'below' : 'above'} normal`);

// The middle of a sorted list: its place (73.5 between the 74th and 75th of 148) and its value.
function middle(values) {
  const at = (values.length - 1) / 2;
  return { at, value: (values[Math.floor(at)] + values[Math.ceil(at)]) / 2 };
}

function stateTitle(wells) {
  const mid = middle(wells.map((w) => w.ft)).value;
  const far = wells.filter((w) => w.ft <= -FAR).length;
  if (Math.abs(mid) < 0.05) {
    return 'Half of the wells are at normal or below';
  }
  return `Half of the wells are ${feet(mid)} or more ${mid < 0 ? 'below' : 'above'} normal`
    + (mid < 0 && far ? `, ${far} are ${FAR} feet or more` : '');
}

// A county keeps the statewide chart when it has no well, or none with daily levels today: the title says which.
function stemTitle(place, wells, own, nearest) {
  if (place.statewide || !own) {
    return stateTitle(wells);
  }
  if (own.wells) {
    return `No daily levels today for the wells of ${place.name}; these are all of Missouri's`;
  }
  return `${place.name} has no monitoring well${nearest ? `; the nearest is ${nearest.name}` : ''}`;
}

function stemChart(place, { wells, date, unranked }, own) {
  const colors = Object.fromEntries(place.meta.site_classes.map((c) => [c.label, c.color]));
  const low = wells[0];
  const high = wells[wells.length - 1];
  const nearest = own && own.nearest ? wells.findIndex((w) => w.site_no === own.nearest) : -1;
  const half = middle(wells.map((w) => w.ft));
  const mark = nearest >= 0 ? { at: nearest, text: `Nearest: ${against(wells[nearest].ft)}` }
    : { at: half.at, text: place.phone ? `Middle: ${against(half.value).replace(' normal', '')}` : `Middle well: ${against(half.value)}` };
  return {
    title: stemTitle(place, wells, own, wells[nearest]),
    note: 'Each stem is one well, lowest first',
    key: place.meta.site_classes.slice(0, 5).map((c) => ({ color: c.color, text: place.phone ? c.label.replace(' normal', '') : c.label })),
    summary: `One stem for each of ${wells.length} wells, ${shortDay(date)}, from the farthest below normal, ${low.name} in ${low.county} `
      + `(${against(low.ft)}), to the farthest above, ${high.name} in ${high.county} (${against(high.ft)}).`
      + (unranked ? ` Not drawn: ${plural(unranked, 'well')} with too short a record.` : ''),
    table: { columns: ['site_no', 'well', 'county', 'feet_from_normal', 'class'],
      rows: wells.map((w) => [w.site_no, w.name, w.county, w.ft, w.level]) },
    placeOf: ({ index }) => (wells[index] ? { well: wells[index].site_no } : null),
    elementsOf: (at) => wells.flatMap((w, index) => ((at.well ? w.site_no === at.well : w.fips === at.fips) ? [{ datasetIndex: 0, index }] : [])),
    config: chartConfig({
      labels: wells.map((w) => w.site_no),
      datasets: [{
        data: wells.map((w) => [0, drawn(w.ft)]),
        backgroundColor: wells.map((w) => colors[w.level]),
        barThickness: Math.max(1.4, Math.min(3, (place.width - 60) / wells.length / 2.6)),
        minBarLength: 2,
      }],
      x: { ticks: { display: false }, border: { display: false } },
      y: {
        min: Math.min(-4, drawn(low.ft) - 0.6),
        max: Math.max(4, drawn(high.ft) + 0.6),
        afterBuildTicks: (scale) => {
          scale.ticks = (place.height < 90 ? LOW_TICKS : TICKS).map((ft) => ({ value: drawn(ft) })).filter((t) => t.value >= scale.min && t.value <= scale.max);
        },
        ticks: { callback: (v) => (v === 0 ? '0' : `${v > 0 ? '+' : '-'}${Math.round(v * v)} ft`) },
      },
      padding: { bottom: 6, top: 6 },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? `${wells[items[0].dataIndex].name}, ${wells[items[0].dataIndex].county}` : ''),
          label: (item) => [`${against(wells[item.dataIndex].ft)} for the date`, wells[item.dataIndex].level],
        },
      },
      plugins: [refLine({ value: 0, color: INK, width: 1.4 }), stemHeads(wells, colors), stemWords(wells, mark, place.phone)],
    }),
  };
}

// The map's square at the end of each stem, where there is room for it.
function stemHeads(wells, colors) {
  return {
    id: 'stemHeads',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const size = Math.min(7, x.width / wells.length - 1.5);
      if (size < 4) {
        return;
      }
      ctx.save();
      ctx.lineWidth = 1;
      ctx.strokeStyle = NAVY;
      wells.forEach((w, i) => {
        ctx.fillStyle = colors[w.level];
        const px = Math.round(x.getPixelForValue(i) - size / 2) + 0.5;
        const py = Math.round(y.getPixelForValue(drawn(w.ft)) - size / 2) + 0.5;
        ctx.fillRect(px, py, size, size);
        ctx.strokeRect(px, py, size, size);
      });
      ctx.restore();
    },
  };
}

// The sorted stems leave the upper left and the lower right of the plot empty: the words there say what the zero line
// is, name the two wells at the ends, and point at one well (the middle one, or the one nearest to the county).
function stemWords(wells, mark, phone) {
  return {
    id: 'stemWords',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { right, top, bottom }, scales: { x, y } } = c;
      const zero = y.getPixelForValue(0);
      const say = (text, at, height, align, color, weight = 400) => {
        ctx.font = `${weight} 11px ${FONT_FAMILY}`;
        ctx.textAlign = align;
        ctx.fillStyle = color;
        ctx.fillText(text, at, height);
      };
      const low = wells[0];
      const high = wells[wells.length - 1];
      ctx.save();
      ctx.textBaseline = 'middle';
      // beside the first (last) stem that is short enough to leave the words' line free
      const tip = (w) => y.getPixelForValue(drawn(w.ft));
      const spot = (i) => x.left + (x.width * (i + 0.5)) / wells.length;
      const free = Math.max(0, wells.findIndex((w) => tip(w) < bottom - 18));
      const taken = Math.max(0, wells.findIndex((w) => tip(w) < top + 18));
      say(`${phone ? 'Lowest' : 'Farthest below'}: ${low.name}, ${feet(low.ft)}`, spot(free) + 6, bottom - 7, 'left', INK2);
      say(`${phone ? 'Highest' : 'Farthest above'}: ${high.name}, ${feet(high.ft)}`, spot(taken) - 8, top + 7, 'right', INK2);
      say('Normal for the date', right - 4, zero + 10, 'right', INK, 600);
      // the pointer: words left or right of a thin line down to the well
      const at = spot(mark.at);
      const height = zero - Math.min(26, (zero - top) * 0.45);
      // (the font is still the bold one of the line above) left of the line when the tall stems at the right end are near
      const toLeft = at + 5 + ctx.measureText(mark.text).width > right - 0.12 * x.width;
      say(mark.text, toLeft ? at - 5 : at + 5, height, toLeft ? 'right' : 'left', NAVY, 600);
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(at, height - 6);
      ctx.lineTo(at, Math.min(zero, tip(wells[Math.round(mark.at)])) - 1);
      ctx.stroke();
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ county: a year of its featured well
function countyChart(place, own) {
  const { well, start, values, p25, p50, p75 } = own;
  const first = dayNumber(start);
  const last = dayNumber(well.date);
  const days = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const at = (list) => days.map((x, i) => ({ x, y: Number.isFinite(list[i]) ? list[i] : null }));
  const seen = days.map((x, i) => values[i]).filter(Number.isFinite);
  const ranked = Number.isFinite(well.ft) && p50.some(Number.isFinite);
  const which = own.wells === 1 ? "The county's only monitoring well"
    : `${ranked ? 'The lowest for the date' : 'One'} of the county's ${own.wells} wells`;
  const line = (list, extra) => ({ type: 'line', data: at(list), pointRadius: 0, pointHoverRadius: 0, borderWidth: 0, ...extra });
  const levels = [...seen, ...(ranked ? [...p25, ...p75].filter(Number.isFinite) : [])];
  const pad = Math.max(0.3, (Math.max(...levels) - Math.min(...levels)) * 0.06);
  return {
    title: ranked ? `The ${well.name} is ${against(well.ft)} for the date` : `The ${well.name} has too short a record to say what is normal`,
    note: which,
    key: [{ color: WATER, text: 'Water level, feet below the ground', mark: 'line' }, ...(ranked
      ? [{ color: INK2, text: 'Normal', mark: 'dash' }, { color: RANGE, text: 'Normal range', mark: 'band' }] : [])],
    summary: `Daily depth to water in the ${well.name}, ${shortDay(start)} to ${shortDay(well.date)}, in feet below the ground: `
      + `from ${fixed(Math.min(...seen))} (highest water) to ${fixed(Math.max(...seen))} (lowest water), latest ${fixed(seen[seen.length - 1])}.`
      + (ranked ? ` It is ${against(well.ft)} for the date; for this well that is: ${well.level.toLowerCase()}.` : ''),
    table: { columns: ['date', 'depth_ft', 'normal_low_depth_ft', 'normal_depth_ft', 'normal_high_depth_ft'],
      rows: days.map((x, i) => [isoOf(x), ...[values, p25, p50, p75].map((list) => list[i] ?? null)]) },
    placeOf: () => ({ well: well.site_no }),
    config: chartConfig({
      type: 'line',
      datasets: [
        // filled down to the bottom of the plot, so the line reads as the water's surface
        line(values, { borderColor: WATER, borderWidth: 2.2, pointHoverRadius: 4, pointHoverBackgroundColor: WATER, fill: 'start', backgroundColor: WATER_BODY }),
        ...(ranked ? [
          line(p50, { borderColor: INK2, borderWidth: 1.4, borderDash: [5, 4] }),
          line(p25, { fill: '+1', backgroundColor: RANGE }),
          line(p75, {}),
        ] : []),
      ],
      x: timeScale(first, last),
      y: {
        reverse: true,     // depth: less water is lower on the chart
        min: Math.min(...levels) - pad,
        max: Math.max(...levels) + pad,
        ticks: { autoSkip: true, maxTicksLimit: 5, includeBounds: false, callback: (v) => `${fixed(v, Number.isInteger(v) ? 0 : 1)} ft` },
      },
      padding: { right: ranked ? (place.phone ? 62 : 118) : 10 },
      tooltip: {
        filter: (item) => item.datasetIndex === 0 && Number.isFinite(item.raw.y),
        callbacks: {
          title: (items) => (items.length ? shortDay(isoOf(items[0].raw.x)) : ''),
          label: ({ raw, dataIndex: i }) => [`Water ${fixed(raw.y)} feet below the ground`,
            Number.isFinite(p50[i]) ? `Normal for the date: ${fixed(p50[i])}` : '',
            Number.isFinite(p50[i]) ? capital(against(p50[i] - raw.y)) : ''],
        },
      },
      plugins: [moreWater(), ...(ranked ? [gapMark(well.ft, days, values, p50, place.phone)] : [])],
    }),
  };
}

const capital = (text) => text[0].toUpperCase() + text.slice(1);

// The axis counts feet down from the ground, so the reader is told which way is more water.
function moreWater() {
  return {
    id: 'moreWater',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, top } } = c;
      ctx.save();
      ctx.font = `11px ${FONT_FAMILY}`;
      ctx.fillStyle = INK2;
      ctx.textBaseline = 'middle';
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)';   // a white edge keeps the words clear of the lines
      ctx.lineWidth = 4;
      ctx.strokeText('↑ More water', left + 6, top + 7);
      ctx.fillText('↑ More water', left + 6, top + 7);
      ctx.restore();
    },
  };
}

// The gap to normal at the newest day: a bracket right of the plot with the feet beside it.
function gapMark(ft, days, values, normals, phone) {
  const newest = days.findLastIndex((x, i) => Number.isFinite(values[i]) && Number.isFinite(normals[i]));
  return {
    id: 'gapMark',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const at = x.getPixelForValue(days[days.length - 1]) + 7;
      const a = y.getPixelForValue(values[newest]);
      const b = y.getPixelForValue(normals[newest]);
      if (newest < 0) {
        return;
      }
      ctx.save();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(at - 4, a);
      ctx.lineTo(at, a);
      ctx.lineTo(at, b);
      ctx.lineTo(at - 4, b);
      ctx.stroke();
      ctx.fillStyle = INK;
      ctx.textBaseline = 'middle';
      ctx.font = `600 12px ${FONT_FAMILY}`;
      const words = Math.abs(ft) < 0.05 ? ['At', 'normal']
        : [`${fixed(Math.abs(ft), Math.abs(ft) >= 99.5 ? 0 : 1)} ft`, `${ft < 0 ? 'below' : 'above'}${phone ? '' : ' normal'}`];
      ctx.fillText(words[0], at + 6, (a + b) / 2 - 7);
      ctx.font = `11px ${FONT_FAMILY}`;
      ctx.fillText(words[1], at + 6, (a + b) / 2 + 7);
      ctx.restore();
    },
  };
}
