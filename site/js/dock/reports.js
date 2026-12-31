// Condition reports: when did people report, and what did they see? One mark per report on its day, piled away from the
// band of near-normal reports: wet ones above it, dry ones below, the most severe farthest out. A dry spell reads as
// marks hanging low, and its end as the piles below getting shorter. For a county its own reports are in full color
// and the rest of Missouri's faded; a county nobody has reported from shows its neighbors' reports instead. The marks
// are the map's own points (views/reports.geojson: circles CMOR, squares CoCoRaHS, the same colors); dock/reports.json
// adds the first and last day of the period and each county's neighbors.
import {
  chartConfig, dayNumber, isoOf, shortDay, plural, FONT_FAMILY, INK, INK2,
} from './tools.js';

export const files = ['views/reports.geojson', 'dock/reports.json'];

const NORMAL = 3;             // the seven conditions run from 0 (severely dry) to 6 (severely wet)
const SIDES = [
  { name: 'Wet', holds: (level) => level > NORMAL },
  { name: 'Near normal', phone: 'Normal', holds: (level) => level === NORMAL },
  { name: 'Dry', holds: (level) => level < NORMAL },
];
const RADIUS = { most: 7.5, least: 1.6, step: 0.1 };   // px: as large as the piles allow
const SQUARE = 1.25;          // a square's half diagonal against a circle's radius, so both look the same size
const GAP = 1.4;              // px between marks
const NAMES = { page: 84, phone: 52 };   // px left of the plot for the names of the sides
const AXIS = 26;              // px under the plot for the dates
const TOP = 4;
const RIGHT = 18;             // half of the last date's label
const FADED = 0.2;            // opacity of the reports from elsewhere, in a county's chart
const QUOTE = 120;            // characters of the observer's own words in the tooltip
const HALF = 30;              // days: the last 30 are compared with the 30 before
const CLEAR_SHIFT = 0.1;      // the title speaks of a change of at least 10 points in the share of severely dry reports

// ------------------------------------------------------------------ the reports
// Oldest first. The point's color is its condition (the map's own classes); a CoCoRaHS report can leave the condition
// out (level -1), and such a report is counted but has no place on this scale.
function readReports(points, classes) {
  return points.features.map(({ properties: p }) => ({
    id: p.id,
    fips: p.fips,
    county: p.name,
    date: p.date,
    day: dayNumber(p.date),
    level: classes.findIndex(([color]) => color === p.color),
    color: p.color,
    square: p.shape === 'square',
    // The lines are the condition, the impacts, the ratings of crops and pasture (some), the observer's words (some).
    words: p.lines.slice(2).find((line) => !/^(Crops|Pasture): /.test(line)) || '',
  })).reverse();
}

const isDry = (r) => r.level >= 0 && r.level < NORMAL;
const conditionOf = (r, classes) => classes[r.level][1].toLowerCase();

function quoted(words) {
  if (words.length <= QUOTE) {
    return words && `"${words}"`;
  }
  return `"${words.slice(0, QUOTE).replace(/\s+\S*$/, '')}…"`;
}

// ------------------------------------------------------------------ the title
// Statewide: what changed in the 60 days, when the share of severely dry reports clearly did; else what most say.
function stateTitle(all, period) {
  const later = dayNumber(period.last) - HALF + 1;
  const halves = [all.filter((r) => r.day < later), all.filter((r) => r.day >= later)];
  const [before, lately] = halves.map((half) => half.filter((r) => r.level === 0).length);
  const [shareBefore, shareLately] = halves.map((half, i) => (half.length ? [before, lately][i] / half.length : NaN));
  if (lately < before && shareBefore - shareLately >= CLEAR_SHIFT) {
    return `Fewer severely dry reports lately: ${lately} in the last ${HALF} days, ${before} in the ${HALF} before`;
  }
  if (lately > before && shareLately - shareBefore >= CLEAR_SHIFT) {
    return `More severely dry reports lately: ${lately} in the last ${HALF} days, ${before} in the ${HALF} before`;
  }
  const dry = all.filter(isDry).length;
  const since = shortDay(period.first);
  if (!dry) {
    return `No report since ${since} describes dry conditions`;
  }
  return 2 * dry > all.length && all.length > 1 ? `Most reports since ${since} describe dry conditions: ${dry} of ${all.length}`
    : `${dry} of ${plural(all.length, 'report')} since ${since} ${dry === 1 ? 'describes' : 'describe'} dry conditions`;
}

// A county with reports: from the first one to the newest.
function countyTitle(name, mine, classes) {
  const oldest = mine[0];
  const newest = mine[mine.length - 1];
  const says = conditionOf(newest, classes);
  if (mine.length === 1) {
    return `${name}'s one report, on ${shortDay(newest.date)}, says ${says}`;
  }
  if (mine.every((r) => r.level === newest.level)) {
    return `${name}'s ${mine.length} reports ${mine.length === 2 ? 'both' : 'all'} say ${says}`;
  }
  if (oldest.level === newest.level) {
    return `${name}'s newest report, on ${shortDay(newest.date)}, says ${says}, like its first`;
  }
  return `${name}'s reports went from ${conditionOf(oldest, classes)} (${shortDay(oldest.date)}) to ${says} (${shortDay(newest.date)})`;
}

// A county with none: its neighbors'.
function neighborTitle(name, near) {
  if (!near.length) {
    return `No reports from ${name} or its neighbors; these are the rest of Missouri's`;
  }
  const dry = near.filter(isDry).length;
  const how = dry === 0 ? 'none of them dry' : dry < near.length ? `${dry} of them dry` : near.length === 1 ? 'a dry one' : 'all dry';
  return `No reports from ${name}; its neighbors sent ${near.length}, ${how}`;
}

// ------------------------------------------------------------------ the piles
// Puts each report of one side in the first free row, nearest the near-normal band, where its mark touches no other.
// Marks on one day stand on each other, or side by side where the day is wide enough for two. Returns the rows used.
function pile(reports, dayPx, size) {
  const rows = [[]];
  const spots = [0];
  for (let k = 1; (k + 0.5) * size <= dayPx / 2; k += 1) {
    spots.push(k * size, -k * size);
  }
  const outward = [...reports].sort((a, b) => Math.abs(a.level - NORMAL) - Math.abs(b.level - NORMAL) || a.day - b.day);
  outward.forEach((r) => {
    const middle = (r.day + 0.5) * dayPx;
    let row = 0;
    let spot;
    for (;;) {
      const taken = rows[row] || (rows[row] = []);
      spot = spots.find((dx) => taken.every((x) => Math.abs(x - middle - dx) >= size - 0.01));
      if (spot !== undefined) {
        break;
      }
      row += 1;
    }
    rows[row].push(middle + spot);
    r.x = (middle + spot) / dayPx;
    r.row = row;
  });
  return rows.length;
}

// The largest marks whose piles fit the plot, and where each report goes: x in days, y in px from the top of the plot.
function layOut(reports, dayPx, height) {
  let radius = RADIUS.most;
  let size;
  let rows;
  for (;;) {
    size = 2 * radius + GAP;
    rows = SIDES.map((side) => pile(reports.filter((r) => side.holds(r.level)), dayPx, size));
    if (radius <= RADIUS.least || (rows[0] + rows[1] + rows[2]) * size <= height) {
      break;
    }
    radius -= RADIUS.step;
  }
  const total = rows[0] + rows[1] + rows[2];
  const rowPx = Math.min(size, height / total);     // in a flood of reports the smallest marks overlap
  const top = (height - total * rowPx) / 2 + rows[0] * rowPx;   // of the near-normal band
  const bottom = top + rows[1] * rowPx;
  reports.forEach((r) => {
    const out = (r.row + 0.5) * rowPx;
    r.y = r.level > NORMAL ? top - out : r.level < NORMAL ? bottom + out : top + out;
  });
  return { radius, top, bottom };
}

// The band of the near-normal reports, and the names of the three sides at its left.
function sides({ top, bottom }, phone) {
  return {
    id: 'reportSides',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top: plotTop } } = c;
      const [y0, y1] = [top, bottom].map((y) => c.scales.y.getPixelForValue(y));
      ctx.save();
      ctx.fillStyle = '#EEF1F5';
      ctx.fillRect(left, y0, right - left, y1 - y0);
      ctx.font = `600 ${phone ? 11 : 12}px ${FONT_FAMILY}`;
      ctx.fillStyle = INK;
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'right';
      [Math.max(plotTop + 5, y0 - 11), (y0 + y1) / 2, y1 + 11]
        .forEach((y, i) => ctx.fillText((phone && SIDES[i].phone) || SIDES[i].name, left - 8, y));
      ctx.restore();
    },
  };
}

// Dates under the plot: the first and the last day, and the 1st and 15th of the months between.
function dateTicks(first, last) {
  const ticks = [first];
  for (let day = first + 6; day <= last - 6; day += 1) {
    if (/-(01|15)$/.test(isoOf(day))) {
      ticks.push(day);
    }
  }
  return [...ticks, last].map((day) => ({ value: day + 0.5 }));
}

function faded(hex) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16}, ${(n >> 8) & 255}, ${n & 255}, ${FADED})`;
}

function markSet(list, radius, look) {
  const sizes = list.map((r) => (r.square ? radius * SQUARE : radius));
  return {
    data: list,
    order: look === 'faded' ? 1 : 0,
    pointStyle: list.map((r) => (r.square ? 'rect' : 'circle')),
    pointRadius: sizes,
    pointHoverRadius: sizes.map((size) => size + 2),
    pointBackgroundColor: list.map((r) => (look === 'faded' ? faded(r.color) : r.color)),
    pointHoverBackgroundColor: list.map((r) => r.color),
    pointBorderColor: look === 'faded' ? 'rgba(20, 38, 61, 0.14)' : INK,
    pointHoverBorderColor: INK,
    pointBorderWidth: look === 'picked' ? Math.min(1.5, radius / 3) : Math.min(0.7, radius / 6),
  };
}

function keyOf(place, whose) {
  if (whose === 'all') {
    return [{ color: INK2, text: 'Drought observer (CMOR)', mark: 'dot' }, { color: INK2, text: 'Rain observer (CoCoRaHS)' }];
  }
  return [{ color: INK2, text: whose === 'own' ? place.name : 'Neighboring counties' },
    { color: faded(INK2), text: 'Rest of Missouri, faded' }];
}

function countsText(reports, classes) {
  return classes.map(([, name], level) => [reports.filter((r) => r.level === level).length, name.toLowerCase()])
    .filter(([n]) => n).map(([n, name]) => `${n} ${name}`).join(', ');
}

export function build(place, [points, period]) {
  if (!points || !period) {
    return { title: `Condition reports, ${place.name}`, empty: 'The condition reports could not be loaded.' };
  }
  const classes = place.meta.view_classes.reports;
  const all = readReports(points, classes);
  const placed = all.filter((r) => r.level >= 0);
  if (!placed.length) {
    return { title: 'No condition reports to show', empty: all.length ? 'No report of the last 60 days names a condition.'
      : 'No one in Missouri has sent a condition report in the last 60 days.' };
  }
  const own = placed.filter((r) => r.fips === place.fips);
  const near = placed.filter((r) => (period.neighbors[place.fips] || []).includes(r.fips));
  // Whose reports stand out: the county's own, else its neighbors', else everyone's.
  const whose = own.length ? 'own' : near.length && !place.statewide ? 'near' : 'all';
  const picked = { own, near, all: placed }[whose];
  const others = placed.filter((r) => !picked.includes(r));
  const lists = [picked, others];
  const title = place.statewide ? stateTitle(all, period)
    : own.length ? countyTitle(place.name, own, classes) : neighborTitle(place.name, near);

  const first = dayNumber(period.first);
  const last = dayNumber(period.last);
  const names = place.phone ? NAMES.phone : NAMES.page;
  const height = place.height - AXIS - TOP;
  const layout = layOut(placed, (place.width - names - RIGHT) / (last + 1 - first), height);
  const newest = picked[picked.length - 1];
  const from = { own: ` from ${place.name}`, near: ` from the counties around ${place.name}`, all: '' }[whose];
  return {
    title,
    note: `Darker brown is drier.${place.print ? '' : ' Point at a mark to read its report.'}`,
    key: keyOf(place, whose),
    summary: `${plural(picked.length, 'report')}${from}, `
      + `${shortDay(period.first)} to ${shortDay(period.last)}: ${countsText(picked, classes)}. `
      + `The newest is from ${newest.county}, ${shortDay(newest.date)}: ${conditionOf(newest, classes)}.`,
    table: {
      columns: ['date', 'county', 'program', 'condition'],
      rows: placed.map((r) => [r.date, r.county, r.square ? 'CoCoRaHS' : 'CMOR', classes[r.level][1]]),
    },
    config: chartConfig({
      type: 'scatter',
      datasets: [markSet(picked, layout.radius, whose === 'all' ? 'plain' : 'picked'), markSet(others, layout.radius, 'faded')],
      x: {
        type: 'linear',
        min: first,
        max: last + 1,
        afterBuildTicks: (scale) => { scale.ticks = dateTicks(first, last); },
        ticks: { callback: (value) => shortDay(isoOf(Math.floor(value))) },
      },
      y: {
        min: 0,
        max: height,
        reverse: true,
        afterFit: (scale) => { scale.width = names; },
        afterBuildTicks: (scale) => { scale.ticks = []; },
        border: { display: false },
      },
      padding: { top: TOP, right: RIGHT, left: 0 },
      interaction: { mode: 'nearest', intersect: false },
      tooltip: {
        callbacks: {
          title: ([item]) => (item ? `${item.raw.county}, ${shortDay(item.raw.date)}: ${conditionOf(item.raw, classes)}` : ''),
          label: ({ raw }) => [quoted(raw.words) || 'No description with this report', raw.square ? 'Rain observer (CoCoRaHS)' : 'Drought observer (CMOR)'],
        },
      },
      plugins: [sides(layout, place.phone)],
    }),
    placeOf: ({ datasetIndex, index }) => ({ point: lists[datasetIndex][index].id }),
    elementsOf: ({ point, fips }) => lists.flatMap((list, datasetIndex) => list
      .map((r, index) => (r.id === point || r.fips === fips ? { datasetIndex, index } : null)).filter(Boolean)),
  };
}
