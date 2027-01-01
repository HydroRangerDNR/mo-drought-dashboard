// Well level against normal for the date: how far off is each well?
// Statewide: every ranked well is a stem that hangs from, or rises above, its own usual level for the date (the zero
// line), from the farthest below to the farthest above, in the map's colors. A few wells are more than 100 feet off and
// most are within 10, so the feet are drawn on a square-root scale: every stem keeps its true order and its own number,
// the ticks say the feet, and the words on the chart say that long stems are drawn shorter. Values: dock/wlvl.json
// (pipeline/features/g_wells.py), the map's own wells.
// County: the last 12 months of its featured well, depth to water against the normal range of each date
// (dock/wells/<fips>.json). A county without a well keeps the statewide chart, with the nearest well marked.
// "Usual" is the middle of a well's past years for the date, "normal" the map's class: a well that swings by many feet can
// be far below usual and still in its normal range, so only a well of a below-normal class is called below normal.
import { chartConfig, timeScale, refLine, dayNumber, shortDay, isoOf, fixed, plural, INK, INK2, NAVY, FONT_FAMILY } from './tools.js';

const FAR = 20;                        // feet below normal counted in the title
const TICKS = [0, 100, 200, 50, 10];   // feet above and below; the later ones only where the labels stay apart
const LABEL_GAP = 13;                  // px between two labels of an axis
const WIDE = 1300;                     // px of chart width from which a county's longer note fits beside its title and key
const SWINGS = 10;                     // feet from usual at which a "normal" well gets a word of explanation
const TITLE_LETTERS = 95;             // the longest title the dock holds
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

// The first of these titles that the dock holds, else the last, which is the shortest: some wells have long names.
export const thatFits = (...titles) => titles.find((title) => title.length <= TITLE_LETTERS) || titles[titles.length - 1];

// ------------------------------------------------------------------ statewide: a stem per well
const drawn = (ft) => Math.sign(ft) * Math.sqrt(Math.abs(ft));
export const feet = (ft) => `${fixed(Math.abs(ft), Math.abs(ft) >= 99.5 ? 0 : 1)} feet`;
const fromUsual = (ft) => (Math.abs(ft) < 0.05 ? 'at its usual level' : `${feet(ft)} ${ft < 0 ? 'below' : 'above'} usual`);

// "43.5 feet below normal" or "in its normal range": the feet of a well in the words its class allows.
function levelWords({ ft, level }) {
  if (level === 'Normal') {
    return 'in its normal range';
  }
  return Math.abs(ft) < 0.05 ? level.toLowerCase() : `${feet(ft)} ${ft < 0 ? 'below' : 'above'} normal`;
}

// What the color of a stem means for that well.
function classWords({ ft, level }) {
  if (level === 'Normal') {
    return Math.abs(ft) >= SWINGS ? 'In its normal range: it swings by many feet in most years' : 'In its normal range';
  }
  return `${level} for this well`;
}

// "Dec 30, 2026", for descriptions read out without the axis.
export const longDay = (iso) => `${shortDay(iso)}, ${iso.slice(0, 4)}`;

function stateTitle(wells, middle) {
  const far = wells.filter((w) => w.ft <= -FAR).length;
  if (Math.abs(middle) < 0.05) {
    return 'Half of the wells are at their usual level or below';
  }
  return `Half of the wells are ${feet(middle)} or more ${middle < 0 ? 'below' : 'above'} usual`
    + (middle < 0 && far ? `, ${far} ${far === 1 ? 'is' : 'are'} ${FAR} feet or more` : '');
}

// A county keeps the statewide chart when it has no well, or none with daily levels today: the title says which.
function stemTitle(place, { wells, middle }, own, nearest) {
  if (place.statewide || !own) {
    return stateTitle(wells, middle);
  }
  if (own.wells) {
    return `No daily levels today for the wells of ${place.name}; these are all of Missouri's`;
  }
  const none = `No monitoring well in ${place.name}`;
  return nearest ? thatFits(`${none}; the nearest is ${nearest.name}`, none) : none;
}

function stemChart(place, state, own) {
  const { wells, date, unranked, middle } = state;
  const colors = Object.fromEntries(place.meta.site_classes.map((c) => [c.label, c.color]));
  const low = wells[0];
  const high = wells[wells.length - 1];
  const nearest = own && own.nearest ? wells.findIndex((w) => w.site_no === own.nearest) : -1;
  // the well the chart points at: the nearest one, or the middle one (between the 74th and 75th of 148)
  const mark = nearest >= 0 ? { at: nearest, text: `Nearest: ${levelWords(wells[nearest])}` }
    : { at: (wells.length - 1) / 2, text: place.phone ? `Middle: ${fromUsual(middle).replace(/(below|above) usual/, '$1')}` : `Middle well: ${fromUsual(middle)}` };
  const title = stemTitle(place, state, own, wells[nearest]);
  // the longest note that fits beside the title (about 6.6 px a letter) and the color key (about 580 px)
  const room = place.width - 6.6 * title.length - 580;
  return {
    title,
    note: room >= 255 ? 'Length: feet from usual. Color: how unusual' : room >= 115 ? 'Color: how unusual' : '',
    key: place.meta.site_classes.slice(0, 5).map((c) => ({ color: c.color, text: place.phone ? c.label.replace(' normal', '') : c.label })),
    summary: `One stem for each of ${wells.length} wells, ${longDay(date)}: feet from its usual level for the date, from the lowest, ${low.name} in `
      + `${low.county} (${fromUsual(low.ft)}), to the highest, ${high.name} in ${high.county} (${fromUsual(high.ft)}). Long stems are drawn shorter to fit.`
      + (unranked ? ` Not drawn: ${plural(unranked, 'well')} with too short a record.` : ''),
    table: { columns: ['site_no', 'well', 'county', 'feet_from_usual', 'class'],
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
          scale.ticks = stemTicks(scale);
        },
        ticks: { callback: (v) => (v === 0 ? '0' : `${v > 0 ? '+' : '-'}${Math.round(v * v)} ft`) },
      },
      padding: { bottom: 6, top: 6 },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? `${wells[items[0].dataIndex].name}, ${wells[items[0].dataIndex].county}` : ''),
          label: (item) => [`${capital(fromUsual(wells[item.dataIndex].ft))} for the date`, classWords(wells[item.dataIndex])],
        },
      },
      plugins: [refLine({ value: 0, color: INK, width: 1.4 }), stemHeads(wells, colors), stemWords(wells, mark, place.phone)],
    }),
  };
}

// The feet of TICKS that lie on the scale, each kept only where its label stays clear of the ones before it. The scale's
// own height decides, because the dock takes its final size after the chart is built; it still counts about 14 px that the
// row under the plot takes afterwards.
function stemTicks(scale) {
  const pixels = (scale.height - 14) / (scale.max - scale.min);
  const kept = [];
  TICKS.flatMap((ft) => (ft ? [ft, -ft] : [0])).map(drawn).forEach((value) => {
    if (value >= scale.min && value <= scale.max && kept.every((v) => Math.abs(v - value) * pixels >= LABEL_GAP)) {
      kept.push(value);
    }
  });
  return kept.sort((a, b) => a - b).map((value) => ({ value }));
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
// is, name the two wells at the ends, and point at one well (the middle one, or the one nearest to the county). The stem
// under the pointer gets the outline that pointing at its well on the map gives it (render.js).
function stemWords(wells, mark, phone) {
  return {
    id: 'stemWords',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { right, top, bottom }, scales: { x, y } } = c;
      const zero = y.getPixelForValue(0);
      const say = (text, at, height, align, color, weight = 400) => {
        ctx.font = `${weight} 11px ${FONT_FAMILY}`;
        ctx.textAlign = align;
        const wide = ctx.measureText(text).width;
        ctx.fillStyle = 'rgba(255, 255, 255, 0.9)';         // keeps the grid lines out of the words
        ctx.fillRect(align === 'right' ? at - wide - 2 : at - 2, height - 6, wide + 4, 12);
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
      const taken = wells.findIndex((w) => tip(w) < top + 18);           // -1 when every well is near or below its usual level
      const end = (w) => `${w.name}, ${phone ? feet(w.ft) : fromUsual(w.ft)}`;
      const [lowest, highest] = [`Lowest: ${end(low)}`, `Highest: ${end(high)}`];
      const hint = 'Long stems are drawn shorter to fit: read the feet at the left';
      ctx.font = `400 11px ${FONT_FAMILY}`;
      const [wideLow, wideHigh, wideHint] = [lowest, highest, hint].map((text) => ctx.measureText(text).width);
      // where nearly all wells are far below (or above) usual, the words stay in the plot and cross some stems
      const lowAt = Math.min(spot(free) + 6, right - wideLow - 4);
      say(lowest, lowAt, bottom - 7, 'left', INK2);
      say(highest, Math.max(taken < 0 ? right - 4 : spot(taken) - 8, x.left + wideHigh + 4), top + 7, 'right', INK2);
      if (!phone && lowAt + wideLow + 12 < right - 4 - wideHint) {
        say(hint, right - 4, bottom - 7, 'right', INK2);
      }
      say('Usual level for the date', right - 4, zero + 10, 'right', INK, 600);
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
      ctx.lineWidth = 2;
      c.getActiveElements().forEach(({ element }) => ctx.strokeRect(element.x - 3, top, 6, bottom - top));
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ county: a year of its featured well
// Which of the county's wells the chart follows; in the 30-day view too. "Unusually", because the map's class picks it:
// another well can be farther below in feet and still be closer to what is normal for it.
export function whichWell({ wells, well }, width) {
  if (wells === 1) {
    return width < WIDE ? "The county's only well" : "The county's only monitoring well";
  }
  const what = !Number.isFinite(well.ft) ? 'One' : /below/i.test(well.level) ? 'Most unusually low' : 'Lowest for the date';
  return width < WIDE ? `${what} of ${wells} wells` : `${what} of the county's ${wells} wells`;
}

// "Daily levels end Dec 25" on a day when the year of levels could not be refreshed and the map is newer, else ''.
export const levelsEnd = (well) => (well.levels_to ? `Daily levels end ${shortDay(well.levels_to)}; the map is newer` : '');

function countyTitle({ name, ft, level, range_end: end }) {
  if (!Number.isFinite(ft)) {
    return thatFits(`The ${name} has too short a record to say what is normal`, `The ${name} has too short a record to compare`);
  }
  return level === 'Normal' ? thatFits(`The ${name} is ${end ? `at the ${end} end of` : 'in'} its normal range, ${fromUsual(ft)}`,
    `${name}: ${fromUsual(ft)}, in its normal range`)
    : `The ${name} is ${levelWords({ ft, level })} for the date`;
}

function countyChart(place, own) {
  const { well, start, values, p25, p50, p75 } = own;
  const first = dayNumber(start);
  const last = dayNumber(well.date);
  const days = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const at = (list) => days.map((x, i) => ({ x, y: Number.isFinite(list[i]) ? list[i] : null }));
  const seen = days.map((x, i) => values[i]).filter(Number.isFinite);
  const ranked = Number.isFinite(well.ft) && p50.some(Number.isFinite);
  const line = (list, extra) => ({ type: 'line', data: at(list), pointRadius: 0, pointHoverRadius: 0, borderWidth: 0, ...extra });
  const usualNow = p50[days.length - 1];
  const levels = [...seen, ...(ranked ? [...p25, ...p75, usualNow - well.ft].filter(Number.isFinite) : [])];
  return {
    title: countyTitle(well),
    note: levelsEnd(well) || whichWell(own, place.width),
    key: [{ color: WATER, text: 'Water level, feet below the ground', mark: 'line' }, ...(ranked
      ? [{ color: INK2, text: 'Usual level', mark: 'dash' }, { color: RANGE, text: 'Normal range', mark: 'band' }] : [])],
    summary: `Daily depth to water in the ${well.name}, ${longDay(start)} to ${longDay(well.date)}, in feet below the ground: `
      + `from ${fixed(Math.min(...seen))} (highest water) to ${fixed(Math.max(...seen))} (lowest water), latest ${fixed(seen[seen.length - 1])}.`
      + (ranked ? ` Over the last 7 days it averaged ${fromUsual(well.ft)} for the date. ${classWords(well)}.` : ''),
    table: { columns: ['date', 'depth_ft', 'normal_low_depth_ft', 'usual_depth_ft', 'normal_high_depth_ft'],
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
      y: depthAxis(levels, 0.15, 0.06),
      padding: { right: ranked ? (place.phone ? 74 : 118) : 10 },
      tooltip: {
        filter: (item) => item.datasetIndex === 0 && Number.isFinite(item.raw.y),
        callbacks: {
          title: (items) => (items.length ? shortDay(isoOf(items[0].raw.x)) : ''),
          label: ({ raw, dataIndex: i }) => [`Water ${fixed(raw.y)} feet below the ground`,
            Number.isFinite(p50[i]) ? `Usual for the date: ${fixed(p50[i])}` : '',
            Number.isFinite(p50[i]) ? capital(fromUsual(p50[i] - raw.y)) : '',
            ranked && i === days.length - 1 ? `Average of the last 7 days: ${fromUsual(well.ft)}` : ''],
        },
      },
      plugins: [moreWater(), ...(ranked ? [gapMark(well.ft, last, usualNow, place.phone)] : [])],
    }),
  };
}

const capital = (text) => text[0].toUpperCase() + text.slice(1);

// The axis of a county chart: depth, so less water is lower on the chart. above and below: the shares of the range left free
// for words. Its labels are round feet, three or more where they fit well and never fewer than two, so that the reader can
// judge how far the water moved. (The largest step with two labels inside is at least a fifth of the axis.)
const STEPS = [200, 100, 50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1];
export function depthAxis(levels, above, below) {
  const low = Math.min(...levels);
  const high = Math.max(...levels);
  const range = Math.max(0.6, high - low);
  return {
    reverse: true,
    min: low - range * above,
    max: high + range * below,
    afterBuildTicks: (scale) => {
      const { min, max, height } = scale;
      const ticks = (step) => Array.from({ length: Math.max(0, Math.floor(max / step) - Math.ceil(min / step) + 1) },
        (_, i) => ({ value: (Math.ceil(min / step) + i) * step }));
      const fitsWell = (step) => ticks(step).length >= 3 && (step / (max - min)) * height >= LABEL_GAP + 3;
      scale.ticks = ticks(STEPS.find(fitsWell) || STEPS.find((step) => ticks(step).length >= 2));
    },
    ticks: { callback: (v) => `${fixed(v, Math.abs(v - Math.round(v)) < 0.01 ? 0 : 1)} ft` },
  };
}

// The axis counts feet down from the ground, so the reader is told which way is more water.
export function moreWater() {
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

// The gap to usual on the newest day: a bracket right of the plot with the feet beside it. The map compares the average of
// the last 7 days, so the bracket starts there, which may be a little off the end of the daily line.
function gapMark(ft, last, usual, phone) {
  return {
    id: 'gapMark',
    afterDatasetsDraw(c) {
      if (!Number.isFinite(usual)) {
        return;
      }
      const { ctx, chartArea: { top, bottom }, scales: { x, y } } = c;
      const at = x.getPixelForValue(last) + 7;
      const a = y.getPixelForValue(usual - ft);
      const b = y.getPixelForValue(usual);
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
      const words = [...(Math.abs(ft) < 0.05 ? ['At', 'usual level'] : [feet(ft).replace('feet', 'ft'), `${ft < 0 ? 'below' : 'above'} usual`]),
        phone ? '7-day avg' : '7-day average'];
      const middle = Math.min(bottom - 20, Math.max(top + 20, (a + b) / 2));
      words.forEach((text, i) => {
        ctx.font = i ? `11px ${FONT_FAMILY}` : `600 12px ${FONT_FAMILY}`;
        ctx.fillText(text, at + 6, middle + 14 * (i - 1));
      });
      ctx.restore();
    },
  };
}
