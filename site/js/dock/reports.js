// Condition reports: when did people report, and what did they see? One mark per report on its day, piled away from the
// band of near-normal reports: wet ones above it, dry ones below, the most severe farthest out. A dry spell reads as
// marks hanging low, and its end as the piles below getting shorter. A phone has 5 px for a day, so there the marks of
// each week share a column and stay large enough to see and to tap. For a county its own reports are in full color and
// the rest of Missouri's faded; a county nobody has reported from shows its neighbors' reports instead. The marks are
// the map's own points (views/reports.geojson: circles CMOR, squares CoCoRaHS, the same colors); dock/reports.json adds
// the first and last day of the period and each county's neighbors.
//
// How many reports come in says how many people chose to write, not how dry it is, and most come from a few people who
// write every week. So the title compares each place that reports often with itself, and the words say how many places
// the reports of a county come from. (Reports of one program at one point of the map are from one place.)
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
const NAME_ROOM = 13;         // px: each side is at least this high, so the three names never touch
const AXIS = 26;              // px under the plot for the dates
const TOP = 4;
const RIGHT = 18;             // half of the last date's label
const WEEK = 7;               // days: the width of a column on a phone
const FADED = 0.2;            // opacity of the reports from elsewhere, in a county's chart
const QUOTE = 120;            // characters of the observer's own words in the tooltip
const OFTEN = 4;              // reports that make a place report often (REPORT_OFTEN in pipeline/features/f_reports.py)
const FREQUENT_LEAST = 4;     // places that report often the title needs to speak of them

// ------------------------------------------------------------------ the reports
// Oldest first. The point's color is its condition (the map's own classes); an observer can leave the condition out
// (level -1), and such a report is counted but has no place on this scale. The lines of a report are its condition, its
// impacts, the ratings of crops and pasture (some) and the observer's words (some).
const RATINGS = /^(Crops|Pasture): /;

function readReports(points, classes) {
  return points.features.map(({ properties: p, geometry }) => {
    const rest = p.lines.slice(2);
    const ratings = rest.length && RATINGS.test(rest[0]) ? rest.shift() : '';
    return {
      id: p.id,
      fips: p.fips,
      county: p.name,
      date: p.date,
      day: dayNumber(p.date),
      level: classes.findIndex(([color]) => color === p.color),
      color: p.color,
      square: p.shape === 'square',
      place: `${p.shape} ${geometry.coordinates.join()}`,
      words: rest[0] || '',
      signs: [/: none listed$/.test(p.lines[1]) ? '' : lowerAfterColon(p.lines[1]), ratings.replace(' · ', '. ')]
        .filter(Boolean).join('. '),
    };
  }).reverse();
}

// "Impacts: Livestock production, Fire" -> "Impacts: livestock production, fire".
function lowerAfterColon(line) {
  const at = line.indexOf(':');
  return line.slice(0, at) + line.slice(at).toLowerCase();
}

const isRated = (r) => r.level >= 0;
const isDry = (r) => isRated(r) && r.level < NORMAL;
const conditionOf = (r, classes) => classes[r.level][1].toLowerCase();

// The reports of each place, a list of lists.
function placesOf(reports) {
  const places = new Map();
  reports.forEach((r) => places.set(r.place, [...(places.get(r.place) || []), r]));
  return [...places.values()];
}

function quoted(words) {
  if (words.length <= QUOTE) {
    return words && `"${words}"`;
  }
  return `"${words.slice(0, QUOTE).replace(/\s+\S*$/, '')}…"`;
}

// ------------------------------------------------------------------ the title
// Statewide: how the places that report often changed from their first report to the newest, when most of them that
// changed went one way; else what most reports say.
function stateTitle(all, period) {
  const since = shortDay(period.first);
  const often = placesOf(all.filter(isRated)).filter((reports) => reports.length >= OFTEN);
  const steps = often.map((reports) => reports[reports.length - 1].level - reports[0].level);
  const [wetter, drier] = [steps.filter((s) => s > 0).length, steps.filter((s) => s < 0).length];
  const [most, few] = [Math.max(wetter, drier), Math.min(wetter, drier)];
  if (often.length >= FREQUENT_LEAST && 2 * most >= often.length && most >= 2 * few) {
    const [way, other] = wetter > drier ? ['wetter', 'drier'] : ['drier', 'wetter'];
    return { often: true, title: `Since ${since}, ${most} of ${often.length} places that report often got ${way} and ${few || 'none'} got ${other}` };
  }
  const dry = all.filter(isDry).length;
  if (!dry) {
    return { title: `No report since ${since} describes dry conditions` };
  }
  return { title: 2 * dry > all.length && all.length > 1 ? `Most reports since ${since} describe dry conditions: ${dry} of ${all.length}`
    : `${dry} of ${plural(all.length, 'report')} since ${since} ${dry === 1 ? 'describes' : 'describe'} dry conditions` };
}

// The reports of the first or the last day in a list, and what they say: "say mildly dry", "say severely dry and mildly
// dry" (several people can write on one day), "range from severely dry to near normal".
function dayOf(reports, day, classes) {
  const found = reports.filter((r) => r.day === day);
  const levels = [...new Set(found.map((r) => r.level))].sort((a, b) => a - b);
  const names = levels.map((level) => classes[level][1].toLowerCase());
  const one = found.length === 1;
  return {
    level: levels.length === 1 ? levels[0] : null,
    date: shortDay(found[0].date),
    name: names[0],
    places: found.map((r) => r.place),
    subject: `newest report${one ? '' : 's'}, on ${shortDay(found[0].date)},`,
    says: names.length > 2 ? `range from ${names[0]} to ${names[names.length - 1]}` : `${one ? 'says' : 'say'} ${names.join(' and ')}`,
  };
}

// A county with reports: from the first one to the newest.
function countyTitle(name, mine, classes) {
  const rated = mine.filter(isRated);
  const n = mine.length;
  if (!rated.length) {
    return n === 1 ? `${name}'s one report, on ${shortDay(mine[0].date)}, does not name a condition`
      : `${name}'s ${n} reports do not name a condition`;
  }
  const first = dayOf(rated, rated[0].day, classes);
  const newest = dayOf(rated, rated[rated.length - 1].day, classes);
  if (n === 1) {
    return `${name}'s one report, on ${newest.date}, ${newest.says}`;
  }
  const onePlace = placesOf(rated).length === 1;
  if (rated.every((r) => r.level === rated[0].level)) {
    if (rated.length < n) {
      return `${rated.length} of ${name}'s ${n} reports ${rated.length === 1 ? 'names' : 'name'} a condition: ${newest.name}`;
    }
    return onePlace ? `One place in ${name} has reported ${newest.name} ${n === 2 ? 'twice' : `${n} times`} since ${first.date}`
      : `${name}'s ${n} reports ${n === 2 ? 'both' : 'all'} say ${newest.name}`;
  }
  if (newest.level === null || first.level === null) {
    return `${name}'s ${newest.subject} ${newest.says}`;
  }
  if (first.level === newest.level) {
    return `${name}'s ${newest.subject} ${newest.says}, like its first`;
  }
  if (first.places.some((place) => newest.places.includes(place))) {
    return `${onePlace ? `One place in ${name}` : `${name}'s reports`} went from ${first.name} to ${newest.name} since ${first.date}`;
  }
  return `${name}'s newest report${newest.places.length > 1 ? 's' : ''} (${newest.date}) ${newest.says}; the first, ${first.name}`;
}

// A county with none: its neighbors'.
function neighborTitle(name, near, classes) {
  if (!near.length) {
    return `No reports from ${name} or its neighbors; these are the rest of Missouri's`;
  }
  const n = near.length;
  const dry = near.filter(isDry).length;
  const who = new Set(near.map((r) => r.fips)).size === 1 ? `${near[0].county} next door` : 'its neighbors';
  if (n === 1) {
    return `No reports from ${name}; ${who} sent one${isRated(near[0]) ? `, ${conditionOf(near[0], classes)}` : ' with no condition'}`;
  }
  const how = dry === n ? `${n === 2 ? 'both' : 'all'} dry` : `${dry || 'none'} of them dry`;
  return `No reports from ${name}; ${who} sent ${n}, ${how}`;
}

// ------------------------------------------------------------------ the piles
// The part of the time line a report may stand on, [from, to] in days: its day, or on a phone its week, counted back
// from the last day (so the first column can be shorter).
function columnsOf(first, last, byWeek) {
  if (!byWeek) {
    return (day) => [day, day + 1];
  }
  return (day) => {
    const to = last + 1 - WEEK * Math.floor((last - day) / WEEK);
    return [Math.max(first, to - WEEK), to];
  };
}

// Puts each report of one side in the first free row, nearest the near-normal band, where its mark touches no other.
// Marks of one column stand on each other, or side by side where it is wide enough. Returns the number of rows used.
function pile(reports, columnOf, dayPx, size) {
  const rows = [];
  const outward = [...reports].sort((a, b) => Math.abs(a.level - NORMAL) - Math.abs(b.level - NORMAL) || a.day - b.day);
  outward.forEach((r) => {
    const [from, to] = columnOf(r.day);
    const middle = ((from + to) / 2) * dayPx;
    const across = Math.max(1, Math.floor(((to - from) * dayPx + GAP) / size));
    const spots = Array.from({ length: across }, (_, i) => middle + (i - (across - 1) / 2) * size)
      .sort((a, b) => Math.abs(a - middle) - Math.abs(b - middle));
    let row = 0;
    let spot;
    for (;;) {
      const taken = rows[row] || (rows[row] = []);
      spot = spots.find((x) => taken.every((t) => Math.abs(t - x) >= size - 0.01));
      if (spot !== undefined) {
        taken.push(spot);
        break;
      }
      row += 1;
    }
    r.x = spot / dayPx;
    r.row = row;
  });
  return rows.length;
}

// The largest marks whose piles fit the plot, and where each report goes: x in days, y in px from the top of the plot.
function layOut(reports, columnOf, dayPx, height) {
  const groups = SIDES.map((side) => reports.filter((r) => side.holds(r.level)));
  const heights = (rows, rowPx) => rows.map((n) => Math.max(NAME_ROOM, n * rowPx));
  const used = (rows, rowPx) => heights(rows, rowPx).reduce((a, b) => a + b);
  const rowsAt = (radius) => groups.map((group) => pile(group, columnOf, dayPx, 2 * radius + GAP));
  const fits = (radius) => used(rowsAt(radius), 2 * radius + GAP) <= height;
  let radius = RADIUS.most;
  if (!fits(radius)) {                     // halve the range until the largest radius that fits is known
    let tooLarge = radius;
    radius = RADIUS.least;
    while (tooLarge - radius > RADIUS.step) {
      const middle = (radius + tooLarge) / 2;
      [radius, tooLarge] = fits(middle) ? [middle, tooLarge] : [radius, middle];
    }
  }
  const rows = rowsAt(radius);
  let rowPx = 2 * radius + GAP;
  while (used(rows, rowPx) > height && rowPx > 0.1) {
    rowPx *= 0.97;                         // in a flood of reports the smallest marks overlap
  }
  const [wet, normal] = heights(rows, rowPx);
  const top = (height - used(rows, rowPx)) / 2 + wet;   // of the near-normal band
  const bottom = top + normal;
  reports.forEach((r) => {
    const out = (r.row + 0.5) * rowPx;
    r.y = r.level > NORMAL ? top - out : r.level < NORMAL ? bottom + out : (top + bottom - rows[1] * rowPx) / 2 + out;
  });
  return { radius, top, bottom };
}

// The band of the near-normal reports, the names of the three sides at its left, and on a phone the lines between the
// weeks (starts: their first days).
function sides({ top, bottom }, phone, starts) {
  return {
    id: 'reportSides',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top: plotTop, bottom: plotBottom } } = c;
      const [y0, y1] = [top, bottom].map((y) => c.scales.y.getPixelForValue(y));
      ctx.save();
      ctx.fillStyle = '#EEF1F5';
      ctx.fillRect(left, y0, right - left, y1 - y0);
      ctx.fillStyle = '#D5DBE3';
      starts.slice(1).forEach((day) => ctx.fillRect(Math.round(c.scales.x.getPixelForValue(day)), plotTop, 1, plotBottom - plotTop));
      ctx.font = `600 ${phone ? 11 : 12}px ${FONT_FAMILY}`;
      ctx.fillStyle = INK;
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'right';
      [y0 - NAME_ROOM / 2 - 1, (y0 + y1) / 2, y1 + NAME_ROOM / 2 + 1]
        .forEach((y, i) => ctx.fillText((phone && SIDES[i].phone) || SIDES[i].name, left - 8, y));
      ctx.restore();
    },
  };
}

// Dates under the plot: the first and the last day, and the 1st and 15th of the months between; for columns of a week
// the first day of every other one.
function dateTicks(first, last, starts) {
  if (starts.length) {
    const ends = [...starts.slice(1), last + 1];
    return starts.map((day, i) => ({ value: (day + ends[i]) / 2, day })).filter((tick, i) => i % 2 === 0);
  }
  const days = [first];
  for (let day = first + 6; day <= last - 6; day += 1) {
    if (/-(01|15)$/.test(isoOf(day))) {
      days.push(day);
    }
  }
  return [...days, last].map((day) => ({ value: day + 0.5, day }));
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

// In a county's chart the key shows the county's newest mark and the same mark faded, as they are drawn.
function keyOf(place, whose, newest) {
  if (whose === 'all') {
    return [{ color: INK2, text: 'Drought observer (CMOR)', mark: 'dot' }, { color: INK2, text: 'Rain observer (CoCoRaHS)' }];
  }
  const mark = newest.square ? 'box' : 'dot';
  return [{ color: newest.color, text: `${whose === 'own' ? place.name : 'Neighboring counties'}, full color`, mark },
    { color: faded(newest.color), text: 'Rest of Missouri, faded', mark }];
}

function countsText(reports, classes) {
  const counts = classes.map(([, name], level) => [reports.filter((r) => r.level === level).length, name.toLowerCase()]);
  counts.push([reports.filter((r) => !isRated(r)).length, 'with no condition']);
  return counts.filter(([n]) => n).map(([n, name]) => `${n} ${name}`).join(', ');
}

function noteOf(often, unrated, print) {
  return [often ? `Often: ${OFTEN} or more reports.` : 'Darker brown is drier.',
    unrated ? `${plural(unrated, 'report')} with no condition not drawn.` : '',
    print ? '' : 'Point at a mark to read it.'].filter(Boolean).join(' ');
}

// What the tooltip says under the county, the day and the condition: the observer's words, else the impacts and
// ratings on the form; the program, and which of the place's reports it is.
function tipLines(r, places) {
  const same = places.find((reports) => reports.includes(r));
  const which = same.length > 1 ? `, report ${same.indexOf(r) + 1} of ${same.length} from this place` : '';
  return [quoted(r.words) || r.signs || 'No description with this report',
    `${r.square ? 'Rain observer (CoCoRaHS)' : 'Drought observer (CMOR)'}${which}`];
}

export function build(place, [points, period]) {
  if (!points || !period) {
    return { title: `Condition reports, ${place.name}`, empty: 'The condition reports could not be loaded.' };
  }
  const classes = place.meta.view_classes.reports;
  const all = readReports(points, classes);
  const placed = all.filter(isRated);
  if (!placed.length) {
    return { title: 'No condition reports to show', empty: all.length ? 'No report of the last 60 days names a condition.'
      : 'No one in Missouri has sent a condition report in the last 60 days.' };
  }
  const own = all.filter((r) => r.fips === place.fips);
  const near = all.filter((r) => (period.neighbors[place.fips] || []).includes(r.fips));
  // Whose reports stand out: the county's own, else its neighbors', else everyone's.
  const whose = own.some(isRated) ? 'own' : near.some(isRated) ? 'near' : 'all';
  const group = { own, near, all }[whose];
  const picked = group.filter(isRated);
  const lists = [picked, placed.filter((r) => !picked.includes(r))];
  const state = place.statewide ? stateTitle(all, period) : null;
  const title = state ? state.title : own.length ? countyTitle(place.name, own, classes) : neighborTitle(place.name, near, classes);

  const first = dayNumber(period.first);
  const last = dayNumber(period.last);
  const columnOf = columnsOf(first, last, place.phone);
  const starts = [];                       // the first day of each column of a week
  for (let day = first; place.phone && day <= last; [, day] = columnOf(day)) {
    starts.push(day);
  }
  const names = place.phone ? NAMES.phone : NAMES.page;
  const height = place.height - AXIS - TOP;
  const layout = layOut(placed, columnOf, (place.width - names - RIGHT) / (last + 1 - first), height);
  const newest = picked[picked.length - 1];
  const places = placesOf(all);
  const from = { own: ` from ${place.name}`, near: ` from the counties around ${place.name}`, all: '' }[whose];
  return {
    title,
    note: noteOf(state && state.often, all.length - placed.length, place.print),
    key: keyOf(place, whose, newest),
    summary: `${plural(group.length, 'report')}${from} (${plural(placesOf(group).length, 'place')}), `
      + `${shortDay(period.first)} to ${shortDay(period.last)}: ${countsText(group, classes)}. `
      + `The newest is from ${newest.county}, ${shortDay(newest.date)}: ${conditionOf(newest, classes)}.`,
    table: {
      columns: ['date', 'county', 'program', 'condition'],
      rows: all.map((r) => [r.date, r.county, r.square ? 'CoCoRaHS' : 'CMOR', isRated(r) ? classes[r.level][1] : 'Not given']),
    },
    config: chartConfig({
      type: 'scatter',
      datasets: [markSet(picked, layout.radius, whose === 'all' ? 'plain' : 'picked'), markSet(lists[1], layout.radius, 'faded')],
      x: {
        type: 'linear',
        min: first,
        max: last + 1,
        afterBuildTicks: (scale) => { scale.ticks = dateTicks(first, last, starts); },
        ticks: { callback: (value, index, ticks) => shortDay(isoOf(ticks[index].day)) },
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
          label: ({ raw }) => tipLines(raw, places),
        },
      },
      plugins: [sides(layout, place.phone, starts)],
    }),
    placeOf: ({ datasetIndex, index }) => ({ point: lists[datasetIndex][index].id }),
    elementsOf: ({ point, fips }) => lists.flatMap((list, datasetIndex) => list
      .map((r, index) => (r.id === point || r.fips === fips ? { datasetIndex, index } : null)).filter(Boolean)),
  };
}
