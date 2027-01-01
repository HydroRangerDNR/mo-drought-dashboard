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
// streamgage gets the Missouri chart with the nearest ones named and the nearest one's state in the title.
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

// "lower than in 93 of 100 past years", as rank_words in the pipeline. A rank of 4 or 96 is beyond the lowest or highest
// percentile known for the date (gage.known, often [10, 75] for a short record), so the words go no further than that.
// known is null on a rare day when the newest USGS statistics lack the date of a reading kept from an earlier day.
function rankWords({ pctl, known }) {
  if (!known && (pctl < 5 || pctl > 95)) {
    return `among the ${pctl < 5 ? 'lowest' : 'highest'} for the date`;
  }
  if (pctl < 5) {
    return `lower than in more than ${100 - known[0]} of 100 past years`;
  }
  if (pctl > 95) {
    return `higher than in more than ${known[1]} of 100 past years`;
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
  return name.split(/ (?:at|near|above|below|ab|bl) /i)[0];
}

// "is much below normal", "is normal for the date".
function isWhat(gage, classes) {
  const k = classOf(gage.pctl);
  return `is ${classes[k].label.toLowerCase()}${k === 2 ? ' for the date' : ''}`;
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
  return [`${name}: ${rankWords(gage)}`,
    Number.isFinite(gage.usual) ? `${flow}, usually ${flowText(gage.usual)} on this date` : flow];
}

// ------------------------------------------------------------------ dots piled up along the percentile scale
const GAP = 0.7;   // px between two dots

// The stretch of the scale a rank stands for: one percentile (ranks are whole numbers), kept on its own side of a class
// edge. The two open ends are as wide as what is known: all below the 5th percentile, or below the 10th for a record too
// short to have a 5th (never past the class the map gives the dot).
function stretchOf({ pctl, known }) {
  if (pctl < 5) {
    return [0, known ? Math.min(known[0], EDGES[0]) : EDGES[0]];
  }
  if (pctl > 95) {
    return [known ? Math.max(known[1], EDGES[3]) : EDGES[3], 100];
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
    const [from, to] = stretchOf(gage);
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

// The largest dots whose pile stays within the room above the axis; roomAt(x): that room at a place along it, in px.
const LARGEST_DOT = 4.2;

function pileToFit(gages, along, roomAt) {
  let radius = LARGEST_DOT;
  let spots = pile(gages, along, radius);
  while (radius > 1 && spots.some((s) => s.up + radius > roomAt(s.along))) {
    radius -= 0.3;
    spots = pile(gages, along, radius);
  }
  return { radius, spots };
}

const DOT_EDGE = 'rgba(20, 38, 61, 0.6)';
const dotStyle = (radius, colors) => ({   // radius: a function, asked each time the dots are drawn anew
  pointRadius: () => radius(),
  pointHoverRadius: () => radius() + 1.5,
  pointHitRadius: 0,
  pointBackgroundColor: colors,
  pointHoverBackgroundColor: colors,
  pointBorderColor: DOT_EDGE,
  pointHoverBorderColor: NAVY,
  pointBorderWidth: 0.7,
});

// Streamgages as a dataset of piled dots, in the order given. They get their size and places in fit(), called when the
// chart has laid itself out (afterLayout): only then is the room for them known, because a title of two lines or a
// smaller window takes some of it. pointOf(spot): the point of a dot, in the values of its two scales.
function piledDots(gages, classes, pointOf) {
  const data = gages.map((gage) => ({ x: 0, y: 0, gage }));
  let radius = LARGEST_DOT;
  return {
    fit(along, roomAt) {
      const found = pileToFit(gages, along, roomAt);
      radius = found.radius;
      found.spots.forEach((spot, i) => Object.assign(data[i], pointOf(spot, along)));
    },
    dataset: { data, parsing: false, ...dotStyle(() => radius, gages.map((g) => classes[classOf(g.pctl)].color)) },
  };
}

// ------------------------------------------------------------------ Missouri: every streamgage on one scale
const HEAD = 20;        // px at the top for the class names
const LABEL_ROW = 13;   // px per row of river names
const RIVERS_NAMED = 16;
const NAME_FONT = `600 11px ${FONT_FAMILY}`;

// The left end of a name of some width over a dot, kept inside the plot; side: the share of the name left of the dot.
function nameStart(at, width, side, left, right) {
  return Math.min(Math.max(at - width * side, left + 3), right - width - 3);
}

// The five classes behind the dots, each with its count and name, and the names of some streamgages above their dots.
// named: [{ label, gages, indexes, always }], the most important first. A name with no room is left out; the dots leave
// room for the one the title is about (always).
function classesAndNames(classes, counts, dots, named) {
  return {
    id: 'flowClasses',
    // One unit of the y scale is one px, so the piled dots never overlap.
    afterLayout({ ctx, scales: { x, y } }) {
      y.max = y.height;
      y.configure();
      const room = y.height - HEAD;
      const must = named.find((n) => n.always);
      ctx.save();
      ctx.font = NAME_FONT;
      const width = must ? ctx.measureText(must.label).width : 0;
      ctx.restore();
      const from = must ? nameStart((must.gages[0].pctl * x.width) / 100, width, 0.5, 0, x.width) - 12 : 0;
      dots.fit(x.width / 100, (at) => (must && at > from && at < from + width + 24 ? room - LABEL_ROW - 4 : room));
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
      const marks = c.getDatasetMeta(0).data;
      const taken = [];   // boxes of the names and lines drawn so far: [left, right, top, bottom]
      const free = (box) => taken.every((t) => box[1] < t[0] || box[0] > t[1] || box[3] < t[2] || box[2] > t[3]);
      ctx.save();
      ctx.font = NAME_FONT;
      ctx.textBaseline = 'middle';
      const lowest = Math.floor((bottom - top - HEAD) / LABEL_ROW) - 1;
      // A place for a name: as close to its dot as there is room, in the middle over it or to one side. The first try keeps
      // off the dots still to be named (later: their x), so that two rivers side by side both get their names.
      const placeFor = (dot, label, later, always) => {
        const width = ctx.measureText(label).width;
        const reach = dot.options.radius + 2;
        const spot = (row, side) => {
          const x = nameStart(dot.x, width, side, left, right);
          const y = top + HEAD + LABEL_ROW * (row + 0.5);
          return { x, y, box: [x - 5, x + width + 5, y - 6, y + 6], line: [dot.x - 3, dot.x + 3, y + 6, dot.y] };
        };
        for (const avoided of [later, []]) {
          for (let row = lowest; row >= 0; row -= 1) {
            for (const side of [0.5, 0.05, 0.95]) {
              const at = spot(row, side);
              if (at.y + 12 < dot.y && free(at.box) && free(at.line)
                  && !avoided.some((x) => x > at.box[0] - 3 && x < at.box[1] + 3)
                  && !marks.some((d) => d.x > at.x - reach && d.x < at.x + width + reach && d.y < at.y + 6 + reach)) {
                return at;
              }
            }
          }
        }
        return always ? spot(0, 0.5) : null;
      };
      named.forEach(({ label, indexes, always }, i) => {
        const mine = indexes.map((index) => marks[index]).sort((a, b) => a.y - b.y);
        const dot = mine[0];   // the upper one, when two rivers share a name line
        const at = placeFor(dot, label, named.slice(i + 1).map((n) => marks[n.indexes[0]].x), always);
        if (!at) {
          return;
        }
        taken.push(at.box, at.line);
        const x = Math.round(dot.x) + 0.5;
        ctx.strokeStyle = INK2;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, at.y + 7);
        ctx.lineTo(x, dot.y - dot.options.radius);
        ctx.stroke();
        ctx.strokeStyle = NAVY;
        ctx.lineWidth = 1.8;
        mine.forEach((d) => {
          ctx.beginPath();
          ctx.arc(d.x, d.y, d.options.radius + 0.6, 0, 2 * Math.PI);
          ctx.stroke();
        });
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

// The largest streamgage (by usual flow) of each of the rivers that carry the most water: a river's name stands at the
// same place on every screen, or is left out. So is a river whose largest streamgage is above the last percentile known
// for it when that is not yet the class it is drawn in: where it really stands is not known.
function biggestRivers(ranked) {
  const rivers = new Map();
  [...ranked].sort((a, b) => (b.usual || 0) - (a.usual || 0)).forEach((gage) => {
    if (!rivers.has(riverOf(gage.name))) {
      rivers.set(riverOf(gage.name), gage);
    }
  });
  const named = [];
  [...rivers].slice(0, RIVERS_NAMED).filter(([, gage]) => gage.pctl <= 95 || (gage.known && gage.known[1] >= EDGES[3])).forEach(([label, gage]) => {
    const same = named.find((n) => n.gages[0].pctl === gage.pctl);
    if (same && same.gages.length === 1) {   // dots one on the other share a line: "Mississippi River, Missouri River"
      same.label += `, ${label}`;
      same.gages.push(gage);
    } else if (!same) {
      named.push({ label, gages: [gage] });
    }
  });
  return named;
}

// What the chart says and which dots it names, { title, note, named }: for Missouri, and for a county without a year of
// flow of its own (county: its file).
function stateWords(all, ranked, low, high) {
  return {
    title: `On ${shortDay(all.time.slice(0, 10))}, rivers run low at ${low} streamgages and high at ${high}`,
    note: 'Each dot: one streamgage. Named: the largest one on each of the biggest rivers',
    named: biggestRivers(ranked),
  };
}

function nearestWords(place, county, ranked, classes) {
  const bySite = new Map(ranked.map((g) => [g.site_no, g]));
  const near = county.nearest.filter((n) => bySite.has(n.site_no)).map((n) => ({ gage: bySite.get(n.site_no), miles: n.miles }));
  if (!near.length) {
    return null;
  }
  // "Long-record": when a nearer one is too new to rank, as the data card says.
  const kind = county.nearest[0].site_no === near[0].gage.site_no ? 'streamgage' : 'long-record streamgage';
  return {
    title: `Nearest ${kind} to ${place.name} ${isWhat(near[0].gage, classes)}`,
    note: 'Each dot: one streamgage. Named: the nearest to the center of the county',
    named: near.map(({ gage, miles }, i) => ({ label: `${gage.name}, ${miles} mi`, gages: [gage], always: i === 0 })),
  };
}

// A county with streamgages for which no daily flow came: they are named among all others.
function ownWords(place, county, ranked) {
  const own = ranked.filter((g) => g.fips === place.fips).sort((a, b) => a.pctl - b.pctl);
  const low = own.filter((g) => classOf(g.pctl) < 2).length;
  const count = `${low} of ${own.length} ${own.length === 1 ? 'streamgage' : 'streamgages'} in ${place.name}`;
  return {
    title: own.length ? `${count} ${low === 1 || own.length === 1 ? 'is' : 'are'} below normal`
      : `The streamgages in ${place.name} are too new to compare with normal`,
    note: `Each dot: one streamgage. A year of daily flow is not available for those in ${place.name}`,
    named: own.map((gage, i) => ({ label: gage.name, gages: [gage], always: i === 0 })),
  };
}

// county: the file of a county without a chart of its own; null for Missouri.
function everyGage(place, all, county) {
  const classes = place.meta.site_classes.slice(0, 5);
  const ranked = all.gages.filter((g) => Number.isFinite(g.pctl));
  const counts = classes.map((_, k) => ranked.filter((g) => classOf(g.pctl) === k).length);
  const low = counts[0] + counts[1];
  const high = counts[3] + counts[4];

  const { title, note, named } = (county && (county.gages.length ? ownWords(place, county, ranked)
    : nearestWords(place, county, ranked, classes))) || stateWords(all, ranked, low, high);
  // The named dots are piled last, so they stand on top, where the line from the name reaches them.
  const last = new Set(named.flatMap((n) => n.gages));
  const order = [...ranked].sort((a, b) => last.has(a) - last.has(b) || a.pctl - b.pctl);
  const dots = piledDots(order, classes, (spot, along) => ({ x: spot.along / along, y: spot.up }));
  const labels = named.map((n) => ({ ...n, indexes: n.gages.map((g) => order.indexOf(g)) }));

  const narrow = place.width < NARROW;
  const words = narrow ? SCALE_WORDS_NARROW : SCALE_WORDS;
  return {
    title,
    note,
    // On a phone, which has no note, the key says what a dot is; the classes are too narrow there for their names, all
    // but the middle one.
    key: place.phone ? [{ color: '#FFFFFF', text: 'One streamgage', mark: 'dot' }, ...classes.filter((_, k) => k !== 2)
      .map(({ color, label }) => ({ color, text: label.replace(' normal', ''), mark: 'dot' }))] : [],
    summary: `One dot for each of Missouri's ${ranked.length} ranked streamgages, from lowest to highest for the date: `
      + `${classes.map((c, k) => `${counts[k]} ${c.label.toLowerCase()}`).join(', ')}.`
      + `${county && named.length ? ` Named: ${named.map((n) => `${n.label.replace(/ mi$/, ' miles')} (${classes[classOf(n.gages[0].pctl)].label.toLowerCase()})`).join('; ')}.` : ''}`,
    table: {
      columns: ['streamgage', 'county', 'percentile for the date', 'class', 'flow now, cubic feet per second', 'usual flow for the date (median)'],
      rows: [...ranked].sort((a, b) => a.pctl - b.pctl)
        .map((g) => [g.name, g.county, g.pctl, classes[classOf(g.pctl)].label, g.flow, g.usual]),
    },
    placeOf: ({ index }) => ({ gage: order[index].site_no }),
    elementsOf: (at) => order.flatMap((gage, index) => (
      (at.gage ? gage.site_no === at.gage : gage.fips === at.fips) ? [{ datasetIndex: 0, index }] : [])),
    config: chartConfig({
      type: 'scatter',
      datasets: [dots.dataset],
      padding: { top: 0, right: 6, left: 6 },
      interaction: { mode: 'nearest', intersect: false },
      x: {
        min: 0,
        max: 100,
        afterBuildTicks: (scale) => { scale.ticks = Object.keys(words).map((v) => ({ value: Number(v) })); },
        ticks: { align: narrow ? 'inner' : 'center', callback: (v) => words[v] },
      },
      y: { display: false, min: 0, max: place.height },
      tooltip: {
        callbacks: { title: ([item]) => item.raw.gage.name, label: (item) => gageLines(item.raw.gage, classes) },
      },
      plugins: [classesAndNames(classes, counts, dots, labels)],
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
function stripGround(classes, dots, caption) {
  return {
    id: 'flowStrip',
    afterLayout({ scales: { rank } }) {
      dots.fit(rank.height / 100, () => STRIP.width - 34);   // the words High and Low stand in the last 34 px
    },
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
// with no reading. An edge USGS gives no value for on that date counts as not passed.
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

// Which of the county's streamgages the chart shows. "Lowest" is against each river's own past, not the least water.
function whichGage(gage, gages) {
  if (gages.length === 1) {
    return "The county's only streamgage";
  }
  const ranked = gages.filter((g) => Number.isFinite(g.pctl));
  const lowest = Math.min(...ranked.map((g) => g.pctl));
  const of = `${ranked.length} ${ranked.length < gages.length ? 'long-record ' : ''}gages here`;
  if (gage.pctl !== lowest) {
    return `1 of ${gages.length} gages here`;
  }
  if (classOf(lowest) > 1) {
    return `1 of ${of}, none below normal`;
  }
  const tie = ranked.filter((g) => g.pctl === lowest).length > 1;
  return `Of ${of}, ${tie ? 'among the lowest for their' : 'the lowest for its'} own past`;
}

const TITLE_FITS = 70;      // characters that stay on one line beside the key on most screens
const TITLE_LONGEST = 80;   // and on a wide one; a smaller screen gives such a title two lines
const WHOLE_YEAR = 350;     // days with a reading that count as the whole year

// How many days of a year would usually be low: low is the lowest quarter for the date, so in the long run a quarter of
// them. Not counting the dates whose 25th percentile is no flow at all: on those a creek cannot be low.
function usuallyLow({ p25 }, kinds) {
  return Math.round(kinds.filter((k, i) => k !== null && p25[i] > 0).length / 4);
}

// "Spring River near Waco ran low on 172 of 365 days (usually 91)". A long name first leaves out the days counted, then
// the usual number.
function yearTitle(name, low, compared, usual) {
  if (!low) {
    return `${name} was never low in ${compared} days`;
  }
  const plain = `${name} ran low on ${low} of ${compared} days`;
  const titles = [`${plain} (usually ${usual})`, ...(compared >= WHOLE_YEAR ? [`${name} ran low on ${low} days (usually ${usual})`] : [])];
  const shortest = titles[titles.length - 1];
  return titles.find((title) => title.length <= TITLE_FITS) || (shortest.length <= TITLE_LONGEST ? shortest : plain);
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
  const usual = usuallyLow(county.year, kinds);
  const seen = values.filter(Number.isFinite);
  const known = values.flatMap((v, i) => (Number.isFinite(v) ? [i] : []));   // the days with a reading
  const dayWords = (i) => `${shortDay(isoOf(first + i))}, ${isoOf(first + i).slice(0, 4)}`;

  // A logarithmic scale, as on USGS hydrographs, so a flood and a dry spell both show. It has no zero: a day without
  // flow stands on the axis, whose lowest label then reads 0.
  const shown = [gage.flow, ...seen, ...p25, ...p50, ...p75].filter((v) => v > 0);
  if (!shown.length) {
    shown.push(1);   // a creek without water all year
  }
  const dry = [gage.flow, ...seen].some((v) => v <= 0);
  const min = Math.min(...shown) * (dry ? 0.5 : 0.85);
  const max = Math.max(...shown) * 1.2;

  // The strip needs a second streamgage to show, and room.
  const ranked = county.gages.filter((g) => Number.isFinite(g.pctl)).sort((a, b) => a.pctl - b.pctl);
  const strip = ranked.length > 1 && !place.phone;
  const dots = piledDots(ranked, classes, (spot, along) => ({ x: spot.up + 4, y: spot.along / along }));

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
      ...dotStyle(() => 5, Number.isFinite(gage.pctl) ? classes[classOf(gage.pctl)].color : '#FFFFFF'),
    },
  ];
  if (strip) {
    datasets.push({
      ...dots.dataset,
      xAxisID: 'strip', yAxisID: 'rank', order: 0, clip: false,
      pointBorderColor: ranked.map((g) => (g === gage ? NAVY : DOT_EDGE)),
      pointBorderWidth: ranked.map((g) => (g === gage ? 2 : 0.7)),
    });
  }
  const gageAt = ({ datasetIndex, index }) => datasets[datasetIndex].data[index].gage || gage;

  const config = chartConfig({
    type: 'scatter',
    datasets,
    interaction: { mode: 'dayOrGage', intersect: false },
    padding: { right: strip ? 0 : 10 },
    // It ends just short of tomorrow, so that a month that has not begun is not named.
    x: { ...timeScale(first, today + 0.99), stack: 'year', stackWeight: place.width - STRIP.width - STRIP.gap },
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
    plugins: strip ? [stripGround(classes, dots, ranked.length < county.gages.length
      ? `${ranked.length} of ${county.gages.length} gages now` : `${ranked.length === 2 ? 'Both' : `All ${ranked.length}`} gages now`)] : [],
  });
  if (strip) {
    config.options.scales.strip = {
      type: 'linear', position: 'bottom', stack: 'year', stackWeight: STRIP.width + STRIP.gap, min: -STRIP.gap, max: STRIP.width,
      grid: { display: false }, border: { display: false }, ticks: { display: false },
    };
    config.options.scales.rank = { type: 'linear', display: false, min: 0, max: 100 };
  }
  const title = compared ? yearTitle(gage.name.split(',')[0], low, compared, usual)
    : `${gage.name.split(',')[0]} is too new to compare with normal`;
  const yardstick = `Low on about ${usual} days is usual`;
  const note = compared ? whichGage(gage, county.gages)
    : `${county.gages.length > 1 ? `1 of ${county.gages.length} gages here` : "The county's only streamgage"}, with too short a record`;
  // As much of the note as fits in one line beside the title and the key, or none.
  const room = (place.width - KEY_PX - title.length * 7.5) / 6.3;
  const notes = [note];
  if (compared && !title.includes('(usually')) {
    notes.unshift(`${note}. ${yardstick}`);
  }
  if (county.gages.length > 1) {
    notes.push(`1 of ${county.gages.length} gages here`);
  }
  const keyOf = (k, text) => ({ color: classes[k].color, text: place.phone ? text.replace(' normal', '') : text });
  return {
    title,
    note: notes.find((text) => text.length < room) || '',
    key: [
      { color: NAVY, text: 'Flow, cubic feet per second', mark: 'line' },
      ...(compared ? [
        { color: NORMAL_GREEN_KEY, text: place.phone ? 'Normal range' : 'Normal for the date', mark: 'band' },
        { color: INK2, text: 'Usual flow', mark: 'dash' },
        keyOf(1, 'Below normal'), keyOf(0, 'Much below'), keyOf(3, 'Above normal'),
      ] : []),
    ],
    summary: `${gage.name}. Daily flow from ${dayWords(known[0])} to ${dayWords(known[known.length - 1])}: `
      + `lowest ${flowText(Math.min(...seen))}, highest ${flowText(Math.max(...seen))} cubic feet per second. `
      + `${compared ? `Below normal on ${low} of ${compared} days, much below normal on ${much}. ${yardstick}. ` : ''}`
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
  const title = `${place.name}: streamflow compared with normal`;
  if (!place.statewide && !county) {
    return { title, empty: `The streamflow of ${place.name} could not be loaded.` };
  }
  if (county && county.featured) {   // needs nothing of the statewide file
    window.Chart.Interaction.modes.dayOrGage = dayOrGage;
    return gageYear(place, county);
  }
  if (!all || !all.gages.some((g) => Number.isFinite(g.pctl))) {
    return { title, empty: all ? 'Streamflow is not available today.' : 'Streamflow could not be loaded.' };
  }
  return everyGage(place, all, county || null);
}
