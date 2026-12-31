// Streamflow vs normal: where does every river stand? Two charts.
//
// Missouri: every ranked streamgage as a dot, placed from the driest to the wettest it could be for the date and piled
// up on the axis, in the map's class colors. The pile at the dry end shows at a glance how far the state's rivers lean,
// the biggest rivers are named, and each dot is a streamgage on the map (pointing lights it up, a click opens it). The
// other form tried was the share of streamgages in each class week by week: it told the year well but looked like the
// Drought Monitor's chart and named no river, so the year is told in the story card's paragraph instead.
//
// A county: a year of daily flow at its lowest streamgage against the normal range for each date, the gap filled where
// the river ran low, and at the right edge where the county's other streamgages stand today. A county with no
// streamgage gets the Missouri chart with the nearest ones named.
//
// Values: pipeline/features/g_flow.py (USGS readings, ranks for the date and day-of-year statistics).
import {
  chartConfig, timeScale, dayNumber, isoOf, shortDay, FONT_FAMILY, INK, INK2, NAVY,
} from './tools.js';

export const files = (place) => (place.statewide ? ['dock/flow.json'] : ['dock/flow.json', `dock/flow/${place.fips}.json`]);

// ------------------------------------------------------------------ words
const EDGES = [10, 25, 75, 90];   // percentiles between the map's five classes (percentile_class in the pipeline)

// 0 (much below normal) to 4 (much above normal), as on the map: 25 and 75 are still normal.
function classOf(pctl) {
  return pctl < EDGES[0] ? 0 : pctl < EDGES[1] ? 1 : pctl <= EDGES[2] ? 2 : pctl <= EDGES[3] ? 3 : 4;
}

// The pipeline's ranks stop at the 5th and 95th percentile: 4 stands for anything lower, 96 for anything higher.
function rankWords(pctl) {
  if (pctl < 5) {
    return 'lower than in more than 95 of 100 past years';
  }
  if (pctl > 95) {
    return 'higher than in more than 95 of 100 past years';
  }
  return pctl < 50 ? `lower than in ${100 - pctl} of 100 past years` : `higher than in ${pctl} of 100 past years`;
}

// Flow with sensible digits, as in the pop-ups: 1.29, 47.5, 1,240.
function flowText(q) {
  const digits = q < 10 ? 2 : q < 100 ? 1 : 0;
  return q.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

// "Gasconade River at Jerome" -> "Gasconade River".
function riverOf(name) {
  return name.split(/ (?:at|near|above|below|ab) /i)[0];
}

// What the tooltip says of a streamgage today.
function gageLines(gage, classes) {
  if (!Number.isFinite(gage.pctl)) {
    return [`${flowText(gage.flow)} cubic feet per second`, 'Too short a record to compare with normal'];
  }
  const name = classes[classOf(gage.pctl)].label;
  const flow = `${flowText(gage.flow)} cubic feet per second`;
  if (gage.flow <= 0) {   // no rank in words: it is as low as in every other dry year, often most of them
    return [gage.usual ? `${name}: no flow now, usually ${flowText(gage.usual)}` : `${name} on the map, but often dry on this date`, flow];
  }
  return [`${name}: ${rankWords(gage.pctl)}`,
    Number.isFinite(gage.usual) ? `${flow}, usually ${flowText(gage.usual)} on this date` : flow];
}

// ------------------------------------------------------------------ dots piled up along the percentile scale
const GAP = 0.7;   // px between two dots

// The stretch of the scale a rank stands for: one percentile (ranks are whole numbers), kept on its own side of a class
// edge. The two open ends, below the 5th and above the 95th percentile, are as wide as they really are.
function stretchOf(pctl) {
  if (pctl < 5) {
    return [0, 5];
  }
  if (pctl > 95) {
    return [95, 100];
  }
  const from = [10, 25].includes(pctl) ? pctl : [75, 90].includes(pctl) ? pctl - 1 : pctl - 0.5;
  return [from, from + 1];
}

// Puts each dot in the free spot nearest the axis within its own stretch. along: px per percentile. Returns
// [{ gage, along, up }] in px.
function pile(gages, along, radius) {
  const step = 2 * radius + GAP;
  const spots = [];
  gages.forEach((gage) => {
    const [from, to] = stretchOf(gage.pctl);
    const first = from === 0 ? radius + 1 : from * along;                      // whole dots at the ends of the scale
    const last = Math.max(first, to === 100 ? to * along - radius - 1 : to * along);
    const middle = (first + last) / 2;
    let best = null;
    for (let x = first; x <= last + 0.01; x += 1.5) {
      const near = spots.filter((s) => Math.abs(s.along - x) < step);
      const up = [radius + 1, ...near.map((s) => s.up + Math.sqrt(step ** 2 - (s.along - x) ** 2))]
        .sort((a, b) => a - b)
        .find((y) => near.every((s) => (s.along - x) ** 2 + (s.up - y) ** 2 >= step ** 2 - 0.01));
      if (!best || up < best.up - 0.3 || (up < best.up + 0.3 && Math.abs(x - middle) < Math.abs(best.along - middle))) {
        best = { gage, along: x, up };
      }
    }
    spots.push(best);
  });
  return spots;
}

// The largest dots whose pile leaves the room above it free.
function pileToFit(gages, along, room, largest) {
  let radius = largest;
  let spots = pile(gages, along, radius);
  while (radius > 1.8 && Math.max(...spots.map((s) => s.up)) + radius > room) {
    radius -= 0.3;
    spots = pile(gages, along, radius);
  }
  return { radius, spots };
}

const DOT_EDGE = 'rgba(20, 38, 61, 0.6)';
const dotStyle = (radius, colors) => ({
  pointRadius: radius,
  pointHoverRadius: radius + 1.5,
  pointHitRadius: 0,
  pointBackgroundColor: colors,
  pointHoverBackgroundColor: colors,
  pointBorderColor: DOT_EDGE,
  pointHoverBorderColor: NAVY,
  pointBorderWidth: 0.7,
});

// ------------------------------------------------------------------ Missouri: every streamgage on one scale
const HEAD = 20;        // px at the top for the class names
const LABEL_ROW = 13;   // px per row of river names
const RIVERS_NAMED = 16;

// The five classes behind the dots, each with its count and name, and the names of some rivers above their dots.
// named: [{ label, indexes }], the most important first: the dots that may carry the name, the first with room for it
// does; a name with no room is left out.
function classesAndNames(classes, counts, named) {
  return {
    id: 'flowClasses',
    // One unit of the y scale is one px, whatever height the dock gives the chart, so the dots never overlap.
    afterLayout({ scales: { y } }) {
      y.max = y.height;
      y.configure();
    },
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { top, bottom }, scales: { x } } = c;
      const edges = [0, ...EDGES, 100].map((v) => Math.round(x.getPixelForValue(v)));
      ctx.save();
      ctx.font = `600 11.5px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      classes.forEach(({ color, label }, i) => {
        const [from, to] = [edges[i], edges[i + 1]];
        ctx.fillStyle = color;
        ctx.globalAlpha = 0.13;
        ctx.fillRect(from, top, to - from, bottom - top);
        ctx.globalAlpha = 1;
        ctx.fillRect(from, top, to - from - 1, 3);
        const words = `${counts[i]} ${label.toLowerCase()}`;
        const short = i === 0 ? `${counts[i]} very low` : i === 4 ? `${counts[i]} very high` : String(counts[i]);
        const text = [words, words.replace(' normal', ''), short].find((t) => ctx.measureText(t).width < to - from - 6)
          || String(counts[i]);
        ctx.fillStyle = INK;
        ctx.fillText(text, (from + to) / 2, top + 6);
      });
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top, bottom } } = c;
      const dots = c.getDatasetMeta(0).data;
      const taken = [];   // boxes of the names and lines drawn so far: [left, right, top, bottom]
      const free = (box) => taken.every((t) => box[1] < t[0] || box[0] > t[1] || box[3] < t[2] || box[2] > t[3]);
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textBaseline = 'middle';
      const lowest = Math.floor((bottom - top - HEAD) / LABEL_ROW) - 1;
      const roomFor = (dot, label, highest) => {
        const width = ctx.measureText(label).width;
        const x = Math.min(Math.max(dot.x - width / 2, left + 3), right - width - 3);
        const reach = dot.options.radius + 2;
        for (let row = lowest; row >= highest; row -= 1) {   // as close to its dot as there is room
          const y = top + HEAD + LABEL_ROW * (row + 0.5);
          const box = [x - 5, x + width + 5, y - 6, y + 6];
          const line = [dot.x - 3, dot.x + 3, y + 6, dot.y];
          if (y + 12 < dot.y && free(box) && free(line)
              && !dots.some((d) => d.x > x - reach && d.x < x + width + reach && d.y < y + 6 + reach)) {
            taken.push(box, line);
            return { x, y };
          }
        }
        return null;
      };
      named.forEach(({ label, indexes }) => {
        // The row right under the class names only when no other will do.
        const found = [1, 0].flatMap((highest) => indexes.map((i) => ({ dot: dots[i], highest })))
          .find((t) => { t.at = roomFor(t.dot, label, t.highest); return t.at; });
        if (!found) {
          return;
        }
        const { dot, at } = found;
        const x = Math.round(dot.x) + 0.5;
        ctx.strokeStyle = INK2;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, at.y + 7);
        ctx.lineTo(x, dot.y - dot.options.radius);
        ctx.stroke();
        ctx.strokeStyle = NAVY;
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        ctx.arc(dot.x, dot.y, dot.options.radius + 0.6, 0, 2 * Math.PI);
        ctx.stroke();
        ctx.fillStyle = INK;
        ctx.fillText(label, at.x, at.y);
      });
      ctx.restore();
    },
  };
}

const SCALE_WORDS = {
  10: 'Lower than 9 in 10 years', 25: 'Lower than 3 in 4 years', 50: 'Middle of past years',
  75: 'Higher than 3 in 4 years', 90: 'Higher than 9 in 10 years',
};
const SCALE_WORDS_NARROW = { 0: 'Lowest', 50: 'Middle of past years', 100: 'Highest' };
const NARROW = 900;   // px: below this the scale's words would run into each other

// nearest: [{ gage, miles }] for a county without a streamgage; they are named in place of the biggest rivers.
function everyGage(place, all, nearest) {
  const classes = place.meta.site_classes.slice(0, 5);
  const ranked = all.gages.filter((g) => Number.isFinite(g.pctl));
  const counts = classes.map((_, k) => ranked.filter((g) => classOf(g.pctl) === k).length);
  const low = counts[0] + counts[1];
  const high = counts[3] + counts[4];

  // Names: the nearest streamgages, or the rivers with the most water (by the usual flow of their largest streamgage).
  const near = nearest.filter((n) => Number.isFinite(n.gage.pctl));
  const rivers = new Map();
  [...ranked].sort((a, b) => (b.usual || 0) - (a.usual || 0)).forEach((g) => {
    rivers.set(riverOf(g.name), [...(rivers.get(riverOf(g.name)) || []), g]);
  });
  const wanted = near.length ? near.map((n) => [`${riverOf(n.gage.name)}, ${n.miles} mi`, [n.gage]])
    : [...rivers].slice(0, RIVERS_NAMED);
  // The dots that may be named are piled last, so they stand on top, where the line from the name reaches them.
  const last = new Set(wanted.flatMap(([, gages]) => gages));
  const order = [...ranked].sort((a, b) => last.has(a) - last.has(b) || a.pctl - b.pctl);
  const plot = { width: place.width - 12, height: place.height - 24 };
  const along = plot.width / 100;
  const { radius, spots } = pileToFit(order, along, plot.height - HEAD - (near.length ? LABEL_ROW + 4 : 0), 4.2);
  const named = wanted.map(([label, gages]) => ({
    label, indexes: gages.map((gage) => spots.findIndex((s) => s.gage === gage)),
  }));

  const narrow = place.width < NARROW;
  const words = narrow ? SCALE_WORDS_NARROW : SCALE_WORDS;
  return {
    title: nearest.length
      ? `No streamgage in ${place.name}. Nearest: ${riverOf(nearest[0].gage.name)}, ${nearest[0].miles} miles away`
      : `On ${shortDay(all.time.slice(0, 10))}, rivers run low at ${low} streamgages and high at ${high}`,
    note: 'Each dot: one streamgage, placed against past years on this date',
    // On a phone the classes are too narrow for their names, all but the middle one.
    key: place.phone ? classes.filter((_, k) => k !== 2)
      .map(({ color, label }) => ({ color, text: label.replace(' normal', ''), mark: 'dot' })) : [],
    summary: `One dot for each of Missouri's ${ranked.length} ranked streamgages, from lowest to highest for the date: `
      + `${classes.map((c, k) => `${counts[k]} ${c.label.toLowerCase()}`).join(', ')}.`,
    table: {
      columns: ['streamgage', 'county', 'percentile for the date', 'class', 'flow now, cubic feet per second', 'usual flow for the date (median)'],
      rows: [...ranked].sort((a, b) => a.pctl - b.pctl)
        .map((g) => [g.name, g.county, g.pctl, classes[classOf(g.pctl)].label, g.flow, g.usual]),
    },
    placeOf: ({ index }) => ({ gage: spots[index].gage.site_no }),
    elementsOf: (at) => spots.flatMap((s, index) => (
      (at.gage ? s.gage.site_no === at.gage : s.gage.fips === at.fips) ? [{ datasetIndex: 0, index }] : [])),
    config: chartConfig({
      type: 'scatter',
      datasets: [{
        data: spots.map((s) => ({ x: s.along / along, y: s.up, gage: s.gage })),
        ...dotStyle(radius, spots.map((s) => classes[classOf(s.gage.pctl)].color)),
      }],
      padding: { top: 0, right: 6, left: 6 },
      interaction: { mode: 'nearest', intersect: false },
      x: {
        min: 0,
        max: 100,
        afterBuildTicks: (scale) => { scale.ticks = Object.keys(words).map((v) => ({ value: Number(v) })); },
        ticks: { align: narrow ? 'inner' : 'center', callback: (v) => words[v] },
      },
      y: { display: false, min: 0, max: plot.height },
      tooltip: {
        callbacks: { title: ([item]) => item.raw.gage.name, label: (item) => gageLines(item.raw.gage, classes) },
      },
      plugins: [classesAndNames(classes, counts, named)],
    }),
  };
}

// ------------------------------------------------------------------ a county: its lowest streamgage's year
const STRIP = { width: 104, gap: 34 };   // px of the strip of the county's other streamgages, and before it
const KEY_PX = 690;   // about the width of the color key and the gaps beside it, on a desktop
const NORMAL_GREEN = 'rgba(65, 163, 90, 0.24)';   // the map's "Normal" color, light enough to lie behind the line
const NORMAL_GREEN_KEY = '#CFE8D5';               // the same on white

// Tick values of a logarithmic axis: the closest of these patterns whose labels stay TICK_PX apart (powers of ten alone
// for a creek that runs from a trickle to a flood, 1.5, 2, 3, 5 and 7 between them for a spring that hardly changes).
const TICK_PATTERNS = [[1, 1.5, 2, 3, 5, 7], [1, 2, 5], [1, 3], [1]];
const TICK_PX = 14;

function logTicks(min, max, height) {
  const px = (a, b) => (Math.log(b / a) / Math.log(max / min)) * height;
  const lists = TICK_PATTERNS.map((leads) => {
    const list = [];
    for (let power = Math.floor(Math.log10(min)); power <= Math.ceil(Math.log10(max)); power += 1) {
      leads.forEach((lead) => list.push(Number((lead * 10 ** power).toPrecision(2))));
    }
    return list.filter((v) => v >= min && v <= max);
  });
  const apart = (list) => list.every((v, i) => i === 0 || px(list[i - 1], v) >= TICK_PX);
  const thinned = (list) => list
    .reduce((kept, v) => (kept.length && px(kept[kept.length - 1], v) < TICK_PX ? kept : [...kept, v]), []);
  return lists.find((list) => list.length > 1 && apart(list))
    // A low chart: the plainest pattern that still gives two labels once those too near the one before are left out.
    || [...lists].reverse().map(thinned).find((list) => list.length > 1) || lists[0].slice(0, 1);
}

// Chart.js finds what is pointed at with this: the nearest streamgage in the strip, else the day of the year.
function dayOrGage(chart, event) {
  const at = window.Chart.helpers.getRelativePosition(event, chart);
  const { strip } = chart.scales;
  const inStrip = Boolean(strip) && at.x >= strip.left + STRIP.gap / 2;
  const datasetIndex = inStrip ? chart.data.datasets.findIndex((d) => d.xAxisID === 'strip') : 0;
  let best = null;
  chart.getDatasetMeta(datasetIndex).data.forEach((element, index) => {
    const away = inStrip ? Math.hypot(element.x - at.x, element.y - at.y) : Math.abs(element.x - at.x);
    if (!element.skip && (!best || away < best.away)) {
      best = { away, element, index };
    }
  });
  return best ? [{ element: best.element, datasetIndex, index: best.index }] : [];
}

// The strip's ground: the five classes, lowest at the bottom, over the year's grid lines, and its caption.
function stripGround(classes, caption) {
  return {
    id: 'flowStrip',
    beforeDatasetsDraw(c) {
      const { ctx, scales: { strip, rank } } = c;
      const edges = [0, ...EDGES, 100].map((v) => rank.getPixelForValue(v));
      const left = strip.getPixelForValue(0);
      ctx.save();
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(strip.left + 8, edges[5] - 8, strip.width, edges[0] - edges[5] + 9);   // hides the year's grid lines
      classes.forEach(({ color }, i) => {
        ctx.fillStyle = color;
        ctx.globalAlpha = 0.13;
        ctx.fillRect(left, edges[i + 1], STRIP.width, edges[i] - edges[i + 1]);
        ctx.globalAlpha = 1;
        ctx.fillRect(left, edges[i + 1], 3, edges[i] - edges[i + 1] - 1);
      });
      ctx.fillStyle = INK2;
      ctx.font = `11px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.fillText(caption, left + STRIP.width / 2, edges[0] + 6);
      ctx.textAlign = 'right';
      ctx.fillText('High', strip.right - 4, edges[5] + 3);
      ctx.textBaseline = 'bottom';
      ctx.fillText('Low', strip.right - 4, edges[0] - 2);
      ctx.restore();
    },
  };
}

// The class of each day of the year, as classOf, from the day's flow and the percentiles for its date; null for a day
// with no reading. An edge the record is too thin to give (often the 90th percentile) counts as not passed.
function dayClasses({ values, p10, p25, p75, p90 }) {
  return values.map((v, i) => {
    if (![v, p25[i], p75[i]].every(Number.isFinite)) {
      return null;
    }
    if (v < p25[i]) {
      return Number.isFinite(p10[i]) && v < p10[i] ? 0 : 1;
    }
    return v <= p75[i] ? 2 : Number.isFinite(p90[i]) && v > p90[i] ? 4 : 3;
  });
}

function whichGage(gage, gages) {
  if (gages.length === 1) {
    return "The county's only streamgage";
  }
  const tie = gages.filter((g) => g.pctl === gage.pctl).length > 1;
  return `${tie ? 'Among the lowest' : 'The lowest'} of ${gages.length} gages here`;
}

function gageYear(place, county) {
  const classes = place.meta.site_classes.slice(0, 5);
  const gage = county.gages.find((g) => g.site_no === county.featured);
  const { start, values, p10, p25, p50, p75, p90 } = county.year;
  const first = dayNumber(start);
  const today = dayNumber(county.time.slice(0, 10));
  const kinds = dayClasses(county.year);
  const compared = kinds.filter((k) => k !== null).length;
  const low = kinds.filter((k) => k === 0 || k === 1).length;
  const much = kinds.filter((k) => k === 0).length;
  const seen = values.filter(Number.isFinite);
  const dayWords = (i) => `${shortDay(isoOf(first + i))}, ${isoOf(first + i).slice(0, 4)}`;

  // A logarithmic scale, as on USGS hydrographs, so a flood and a dry spell both show. It has no zero: a day without
  // flow stands on the axis, whose lowest label then reads 0.
  const shown = [gage.flow, ...seen, ...p25, ...p50, ...p75].filter((v) => v > 0);
  const dry = [gage.flow, ...seen].some((v) => v <= 0);
  const min = Math.min(...shown) * (dry ? 0.5 : 0.85);
  const max = Math.max(...shown) * 1.2;
  const height = place.height - 32;

  // The strip needs a second streamgage to show, and room.
  const ranked = county.gages.filter((g) => Number.isFinite(g.pctl)).sort((a, b) => a.pctl - b.pctl);
  const strip = ranked.length > 1 && !place.phone;
  const { radius, spots } = strip ? pileToFit(ranked, height / 100, STRIP.width - 34, 4.2) : { spots: [] };

  // The filled gaps: from the line to the edge of the normal range on the days beyond it. On the other days both sides
  // of a fill are the same, so nothing is drawn. `fill` names the place of the other side in this list.
  const series = (list, own = {}) => ({
    type: 'line', data: list.map((v, i) => ({ x: first + i + 0.5, y: Number.isFinite(v) ? Math.max(v, min) : null, i })),
    pointRadius: 0, pointHoverRadius: 0, borderWidth: 0, borderColor: 'transparent', ...own,
  });
  const beyond = (kind, edge) => values.map((v, i) => (kind.includes(kinds[i]) ? edge[i] : v));
  const datasets = [
    series(values, { borderColor: NAVY, borderWidth: 1.6, pointHoverRadius: 4, pointHoverBackgroundColor: NAVY, order: 1 }),
    series(p50, { borderColor: INK2, borderWidth: 1, borderDash: [4, 3], order: 2 }),
    series(p75, { order: 5 }),
    series(p25, { fill: 2, backgroundColor: NORMAL_GREEN, order: 5 }),
    series(beyond([3, 4], p75), { fill: 0, backgroundColor: classes[3].color, order: 4 }),
    series(beyond([0, 1], p25), { fill: 0, backgroundColor: classes[1].color, order: 4 }),
    series(beyond([0], p10), { fill: 0, backgroundColor: classes[0].color, order: 3 }),
    {
      data: [{ x: today + 0.5, y: Math.max(gage.flow, min), gage }], order: 0, clip: false,
      ...dotStyle(5, Number.isFinite(gage.pctl) ? classes[classOf(gage.pctl)].color : '#FFFFFF'),
    },
  ];
  if (strip) {
    datasets.push({
      xAxisID: 'strip', yAxisID: 'rank', order: 0, clip: false,
      data: spots.map((s) => ({ x: s.up + 4, y: s.along / (height / 100), gage: s.gage })),
      ...dotStyle(radius, spots.map((s) => classes[classOf(s.gage.pctl)].color)),
      pointBorderColor: spots.map((s) => (s.gage === gage ? NAVY : DOT_EDGE)),
      pointBorderWidth: spots.map((s) => (s.gage === gage ? 2 : 0.7)),
    });
  }
  const gageAt = ({ datasetIndex, index }) => datasets[datasetIndex].data[index].gage || gage;

  const config = chartConfig({
    type: 'scatter',
    datasets,
    interaction: { mode: 'dayOrGage', intersect: false },
    padding: { right: strip ? 0 : 10 },
    x: { ...timeScale(first, today + 1), stack: 'year', stackWeight: place.width - STRIP.width - STRIP.gap },
    y: {
      type: 'logarithmic',
      min,
      max,
      afterBuildTicks: (scale) => {
        const clearOfZero = (v) => !dry || (Math.log(v / min) / Math.log(max / min)) * scale.height > 14;
        scale.ticks = [...(dry ? [min] : []), ...logTicks(min, max, scale.height).filter(clearOfZero)].map((value) => ({ value }));
      },
      ticks: { callback: (v) => (dry && v === min ? '0' : v.toLocaleString('en-US', { maximumFractionDigits: 3 })) },
    },
    tooltip: {
      callbacks: {
        title: ([item]) => (item.raw.gage ? item.raw.gage.name : dayWords(item.raw.i)),
        label: (item) => {
          if (item.raw.gage) {
            return gageLines(item.raw.gage, classes);
          }
          const { i } = item.raw;
          const kind = kinds[i] === null ? '' : `: ${classes[kinds[i]].label.toLowerCase()}`;
          return [`${flowText(values[i])} cubic feet per second${kind}`,
            Number.isFinite(p50[i]) ? `Usually ${flowText(p50[i])} on this date` : '',
            kind ? `Normal range ${flowText(p25[i])} to ${flowText(p75[i])}` : ''];
        },
      },
    },
    plugins: strip ? [stripGround(classes, `All ${ranked.length} gages now`)] : [],
  });
  if (strip) {
    config.options.scales.strip = {
      type: 'linear', position: 'bottom', stack: 'year', stackWeight: STRIP.width + STRIP.gap, min: -STRIP.gap, max: STRIP.width,
      grid: { display: false }, border: { display: false }, ticks: { display: false },
    };
    config.options.scales.rank = { type: 'linear', display: false, min: 0, max: 100 };
  }
  const span = kinds.findLastIndex((k) => k !== null) - kinds.findIndex((k) => k !== null) + 1;
  const daysWords = span === compared ? `the last ${compared} days` : `${compared} days with readings`;
  const title = compared ? `${gage.name} ran low on ${low} of ${daysWords}` : `${gage.name}: daily flow over the past year`;
  const note = whichGage(gage, county.gages);
  const keyOf = (k, text) => ({ color: classes[k].color, text: place.phone ? text.replace(' normal', '') : text });
  return {
    title,
    note: place.width - KEY_PX - title.length * 7.5 > note.length * 6.3 ? note : '',   // whole or not at all
    key: [
      { color: NAVY, text: 'Flow, cubic feet per second', mark: 'line' },
      { color: NORMAL_GREEN_KEY, text: place.phone ? 'Normal range' : 'Normal for the date', mark: 'band' },
      { color: INK2, text: 'Usual flow', mark: 'dash' },
      keyOf(1, 'Below normal'), keyOf(0, 'Much below'), keyOf(3, 'Above normal'),
    ],
    summary: `Daily flow from ${dayWords(0)} to ${dayWords(values.length - 1)}: lowest ${flowText(Math.min(...seen))}, highest `
      + `${flowText(Math.max(...seen))} cubic feet per second. Below normal on ${low} of ${compared} days, much below normal on ${much}. `
      + `Now ${flowText(gage.flow)}. ${note}.`,
    table: {
      columns: ['day', `${gage.name}, cubic feet per second`, '10th percentile for the date', '25th percentile', 'median', '75th percentile', '90th percentile'],
      rows: values.map((v, i) => [isoOf(first + i), v, p10[i], p25[i], p50[i], p75[i], p90[i]]),
    },
    placeOf: (element) => ({ gage: gageAt(element).site_no }),
    elementsOf: (at) => datasets.flatMap((set, datasetIndex) => set.data.flatMap((d, index) => (
      at.gage && d.gage && d.gage.site_no === at.gage ? [{ datasetIndex, index }] : []))),
    config,
  };
}

export function build(place, [all, county]) {
  if (!all || !all.gages.some((g) => Number.isFinite(g.pctl))) {
    return { title: `${place.name}: streamflow compared with normal`, empty: 'Streamflow is not available today.' };
  }
  if (county && county.featured) {
    window.Chart.Interaction.modes.dayOrGage = dayOrGage;
    return gageYear(place, county);
  }
  const bySite = new Map(all.gages.map((g) => [g.site_no, g]));
  const nearest = ((county && county.nearest) || [])
    .map((n) => ({ gage: bySite.get(n.site_no), miles: n.miles })).filter((n) => n.gage);
  return everyGage(place, all, nearest);
}
