// How rare is this (feature F5). While its map view is on screen:
//   - the county tooltip says where the county's Palmer index for the latest month ranks among the same month of every
//     year since 1895 ("3rd driest November since 1895"); those lines come with the view's file (views/rare.json,
//     "hover"), written by pipeline/features/f_rare.py;
//   - a block in the right card (#data-extra, or a floating box of its own before the page has that card) gives the
//     context: one bar for the same month of every year with this year outlined and the Palmer scale's bands behind
//     them, how many years were this dry (or wet) and when it last happened, the Palmer scale in plain words with the
//     years counted on each step, and the same month in past Missouri droughts.
// Every number in the block is counted here from the view's chart file (charts/rare_palmer.json, the same file the
// page's Palmer chart loads, so it is no second download), for the selected county or for Missouri.
// The page draws the view, its legend, rail and chart itself.

const FULL_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SERIES = 'Palmer index';      // the series name in charts/rare_palmer.json
const STATEWIDE = '29000';

// The Palmer scale in words, driest first: [words, range, the step's upper edge]. The words are the pipeline's
// (palmer_words in pipeline/sections/s09_words.py), so the rail and this block say the same. The dry steps include their
// edge (-4 is extremely dry); the wet ones do not (+1 is slightly wet).
const SCALE = [
  ['Extremely dry', '-4 or lower', (v) => v <= -4],
  ['Very dry', '-4 to -3', (v) => v <= -3],
  ['Dry', '-3 to -2', (v) => v <= -2],
  ['Slightly dry', '-2 to -1', (v) => v <= -1],
  ['Near normal', '-1 to +1', (v) => v < 1],
  ['Slightly wet', '+1 to +2', (v) => v < 2],
  ['Wet', '+2 or higher', () => true],
];
// The bands drawn behind the bars: the dry steps of the scale, darker for drier, between these Palmer values.
const BANDS = [[-99, -4, 0.30], [-4, -3, 0.22], [-3, -2, 0.15], [-2, -1, 0.08]];

// The map's classes (RARE_CLASS_TOPS in pipeline/features/f_rare.py): percent of years as dry or drier, where
// "percent" is the rank from the driest over the number of years, as the pipeline counts it, so a bar has the color
// its county has on the map.
const CLASS_TOPS = [5, 10, 20, 30, 70];
const CLASS_WORDS = ['Driest 5%', 'Driest 5% to 10%', 'Driest 10% to 20%', 'Driest 20% to 30%', 'Middle 40%',
  'Wettest 30%'];
const MIDDLE = [30, 70];   // a year in this band of percents is "near the middle", not "this dry" or "this wet"
const SINCE = 1950;        // past droughts listed: the ones that began in or after this year

let ctx = null;
let chart = null;          // charts/rare_palmer.json once loaded
let classes = null;        // views/rare.json "classes": [[color, label], ...]
let hoverLines = null;     // fips -> tooltip line
let names = {};            // fips -> county name (places.json)
let block = null;          // the block now on the page
let picked = null;         // a year the reader picked (a bar, a past drought, the "last" year), or null for the latest
let active = false;
const records = {};        // fips -> record, counted once

// ------------------------------------------------------------------ counting
const signed = (v) => `${v >= 0 ? '+' : ''}${v.toFixed(2)}`;
const stepOf = (v) => SCALE.findIndex(([, , holds]) => holds(v));

function ordinal(n) {
  const tens = n % 100;
  const suffix = tens >= 11 && tens <= 13 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th');
  return `${n}${suffix}`;
}

// The latest month of a place among the same month of every year:
//   { years: [{ year, value, dry, wet, share, step }], now, month, full, short, total }.
// dry and wet are ranks (1 + the years strictly drier, or wetter; ties share a rank); share is the rank from the
// driest in percent of the years, which decides the map class; step is the row of the Palmer scale.
function recordOf(fips) {
  if (records[fips] !== undefined) {
    return records[fips];
  }
  const series = (chart.places[fips] || {})[SERIES] || [];
  let last = series.length - 1;
  while (last >= 0 && (series[last] === null || series[last] === undefined)) {
    last -= 1;
  }
  if (last < 0) {
    records[fips] = null;
    return null;
  }
  const month = Number(chart.weeks[last].slice(5, 7));
  const years = [];
  series.forEach((value, i) => {
    if (value !== null && value !== undefined && Number(chart.weeks[i].slice(5, 7)) === month) {
      years.push({ year: Number(chart.weeks[i].slice(0, 4)), value });
    }
  });
  years.forEach((y) => {
    y.dry = 1 + years.filter((o) => o.value < y.value).length;
    y.wet = 1 + years.filter((o) => o.value > y.value).length;
    y.share = (100 * y.dry) / years.length;
    y.step = stepOf(y.value);
  });
  records[fips] = { years, now: years[years.length - 1], month, full: FULL_MONTHS[month - 1],
    short: SHORT_MONTHS[month - 1], total: years.length };
  return records[fips];
}

const isDrySide = (y) => y.dry <= y.wet;
const isMiddle = (y) => y.share > MIDDLE[0] && y.share <= MIDDLE[1];

// "12th driest", "driest", "50th wettest".
function rankText(y) {
  const [n, word] = isDrySide(y) ? [y.dry, 'driest'] : [y.wet, 'wettest'];
  return n === 1 ? word : `${ordinal(n)} ${word}`;
}

function classOf(y) {
  const n = CLASS_TOPS.findIndex((top) => y.share <= top);
  return n < 0 ? CLASS_TOPS.length : n;
}

// The years as dry as this one or drier (or as wet or wetter), this one included, oldest first.
function alikeYears(record) {
  const { years, now } = record;
  return years.filter((y) => (isDrySide(now) ? y.value <= now.value : y.value >= now.value));
}

// The same month in the statewide droughts of the chart file's marks that began in or after SINCE. A drought is a
// labeled mark and the unlabeled marks after it (one long drought shaded as several spells); its driest year for this
// month stands for it. A drought that did not reach this month of any year is left out. Worst droughts first (the
// marks' priority), at most four, then oldest first.
function pastDroughts(record) {
  const two = String(record.month).padStart(2, '0');
  const droughts = [];
  (chart.marks || []).forEach((m) => {
    if (m.label) {
      droughts.push({ priority: m.priority, spells: [m] });
    } else if (droughts.length) {
      droughts[droughts.length - 1].spells.push(m);
    }
  });
  const inSpell = (y, spells) => spells.some((m) => `${y.year}-${two}` >= m.from && `${y.year}-${two}` <= m.to);
  return droughts
    .filter((d) => Number(d.spells[0].from.slice(0, 4)) >= SINCE)
    .sort((a, b) => a.priority - b.priority)
    .map((d) => record.years.filter((y) => y !== record.now && inSpell(y, d.spells)).sort((a, b) => a.value - b.value)[0])
    .filter(Boolean)
    .slice(0, 4)
    .sort((a, b) => a.year - b.year);
}

// ------------------------------------------------------------------ elements
const SVG = 'http://www.w3.org/2000/svg';

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (k === 'onclick') {
      node.addEventListener('click', v);
    } else {
      node.setAttribute(k, v);
    }
  });
  node.append(...children.filter((c) => c !== null && c !== undefined && c !== ''));
  return node;
}

function svgEl(tag, attrs, parent) {
  const node = document.createElementNS(SVG, tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  parent.append(node);
  return node;
}

function yearButton(year) {
  return el('button', { type: 'button', class: 'rare-yearlink', 'data-year': year,
    'aria-label': `${year}: show it on the bars`, onclick: () => pickYear(year) }, String(year));
}

// The context line: how many years were like this one and when it last happened.
function contextLine(record) {
  const { years, now, total, full } = record;
  const first = years[0].year;
  if (isMiddle(now)) {
    const same = total - (now.dry - 1) - (now.wet - 1) - 1;
    return el('p', { class: 'rare-context' }, `Near the middle of the ${total} ${full}s since ${first}: `
      + `${now.dry - 1} were drier${same ? `, ${same} the same` : ''} and ${now.wet - 1} wetter.`);
  }
  const dry = isDrySide(now);
  const alike = alikeYears(record);
  const before = alike[alike.length - 2];
  if (!before) {
    return el('p', { class: 'rare-context' }, `No other ${full} since ${first} was this ${dry ? 'dry' : 'wet'}.`);
  }
  return el('p', { class: 'rare-context' },
    `Counting this one, ${alike.length} of ${total} ${full}s were this ${dry ? 'dry or drier' : 'wet or wetter'}: `
    + `about 1 in ${Math.round(total / alike.length)}. The last before this was `, yearButton(before.year), '.');
}

// One bar per year from 0 to its value, colored like the map, over the bands of the dry steps of the Palmer scale.
// The latest year is outlined, the picked one ringed, and a dashed line marks the latest value across all years.
function barsFigure(record) {
  const { years, now, total } = record;
  const values = years.map((y) => y.value);
  const low = Math.min(-4.5, ...values) * 1.04;
  const high = Math.max(2, ...values) * 1.04;
  const y = (v) => ((high - v) / (high - low)) * 100;
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', `0 0 ${total} 100`);
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('class', 'rare-bars');
  BANDS.forEach(([from, to, alpha]) => {
    const top = y(Math.min(to, high));
    const bottom = y(Math.max(from, low));
    svgEl('rect', { x: 0, width: total, y: top, height: bottom - top, class: 'rare-band',
      'fill-opacity': alpha }, svg);
  });
  svgEl('line', { x1: 0, x2: total, y1: y(0), y2: y(0), class: 'rare-zero' }, svg);
  years.forEach((one, i) => {
    svgEl('rect', { x: i + 0.12, width: 0.76, y: Math.min(y(0), y(one.value)),
      height: Math.max(0.8, Math.abs(y(one.value) - y(0))), fill: classes[classOf(one)][0], 'data-year': one.year,
      class: one === now ? 'rare-bar now' : 'rare-bar' }, svg);
  });
  svgEl('line', { x1: 0, x2: total, y1: y(now.value), y2: y(now.value), class: 'rare-level' }, svg);

  // The labels of the bands at the left, and the year columns (latest, picked) as HTML over the SVG, so their
  // outlines keep their width however the SVG is stretched.
  const side = el('div', { class: 'rare-axis', 'aria-hidden': 'true' });
  [[0, '0'], [-2, '-2'], [-4, '-4']].forEach(([v, label]) => {
    if (v >= low && v <= high) {
      side.append(el('span', { style: `top:${y(v)}%` }, label));
    }
  });
  const step = 100 / total;
  const latest = el('i', { class: 'rare-col latest', style: `left:${years.indexOf(now) * step}%;width:${step}%` });
  const ring = el('i', { class: 'rare-col picked', hidden: '' });
  const plot = el('div', { class: 'rare-plot', role: 'slider', tabindex: '0' }, svg, latest, ring);
  plot.addEventListener('pointermove', (e) => showYear(record, yearAt(record, plot, e.clientX), false));
  plot.addEventListener('pointerleave', () => showYear(record, picked, false));
  plot.addEventListener('click', (e) => pickYear(yearAt(record, plot, e.clientX)));
  plot.addEventListener('keydown', (e) => stepYear(record, e));
  return el('div', { class: 'rare-figure' }, side, plot, yearTicks(record));
}

// The years named under the bars: the first, every 20th where there is room, and the latest.
function yearTicks(record) {
  const { years, total } = record;
  const at = (y) => ((years.indexOf(y) + 0.5) / total) * 100;
  const shown = [years[0], years[years.length - 1]];
  years.filter((y) => y.year % 20 === 0).forEach((y) => {
    if (shown.every((s) => Math.abs(at(s) - at(y)) > 12)) {
      shown.push(y);
    }
  });
  return el('div', { class: 'rare-ticks', 'aria-hidden': 'true' },
    ...shown.map((y) => el('span', { style: `left:${at(y)}%`, class: y === record.now ? 'now' : '' }, String(y.year))));
}

function yearAt(record, plot, x) {
  const box = plot.getBoundingClientRect();
  const i = Math.floor(((x - box.left) / box.width) * record.total);
  return record.years[Math.max(0, Math.min(record.total - 1, i))].year;
}

// Arrow keys step through the years, Home and End jump to the ends, Escape goes back to the latest.
function stepYear(record, e) {
  const last = record.total - 1;
  const at = record.years.findIndex((y) => y.year === (picked || record.now.year));
  const to = { ArrowLeft: at - 1, ArrowDown: at - 1, ArrowRight: at + 1, ArrowUp: at + 1, PageDown: at - 10,
    PageUp: at + 10, Home: 0, End: last }[e.key];
  if (e.key === 'Escape' && picked) {
    e.stopPropagation();
    picked = null;
  } else if (to === undefined) {
    return;
  } else {
    const year = record.years[Math.max(0, Math.min(last, to))].year;
    picked = year === record.now.year ? null : year;
  }
  e.preventDefault();
  showYear(record, picked, true);
}

function pickYear(year) {
  const record = currentRecord();
  if (!record) {
    return;
  }
  picked = year === picked || year === record.now.year ? null : year;
  showYear(record, picked, true);
}

// The readout line names the year being read (pointed at, else picked, else the latest); `marking` also moves the
// picked year's ring and the pressed past drought.
function showYear(record, year, marking) {
  if (!block) {
    return;
  }
  const read = record.years.find((y) => y.year === year) || record.now;
  const text = `Palmer index ${signed(read.value)}, ${SCALE[read.step][0].toLowerCase()}, ${rankText(read)} of ${record.total}`;
  block.querySelector('.rare-read').replaceChildren(el('b', {}, `${record.short} ${read.year}`), `: ${text}`);
  block.querySelectorAll('.rare-step').forEach((row) => row.classList.toggle('on', Number(row.dataset.step) === read.step));
  const plot = block.querySelector('.rare-plot');
  plot.setAttribute('aria-valuetext', `${record.full} ${read.year}, ${text}`);
  plot.setAttribute('aria-valuenow', read.year);
  if (marking) {
    const ring = plot.querySelector('.rare-col.picked');
    const chosen = record.years.find((y) => y.year === picked);
    ring.hidden = !chosen;
    if (chosen) {
      ring.style.left = `${record.years.indexOf(chosen) * (100 / record.total)}%`;
      ring.style.width = `${100 / record.total}%`;
    }
    block.querySelectorAll('[data-year][aria-pressed]').forEach((b) => b.setAttribute('aria-pressed',
      String(Number(b.dataset.year) === picked)));
  }
}

function classKey() {
  return el('div', { class: 'rare-key' }, ...CLASS_WORDS.map((word, i) => el('span', {},
    el('i', { style: `background:${classes[i][0]}` }), word)));
}

// The Palmer scale in words, each step with the years that reached it (a mark per year) and their count.
function scaleRows(record) {
  const groups = SCALE.map((_, n) => record.years.filter((y) => y.step === n));
  const widest = Math.max(...groups.map((g) => g.length));
  return el('div', { class: 'rare-scale' }, ...SCALE.map(([word, range], n) => {
    const marks = document.createElementNS(SVG, 'svg');
    marks.setAttribute('viewBox', `0 0 ${widest} 1`);
    marks.setAttribute('preserveAspectRatio', 'none');
    marks.setAttribute('aria-hidden', 'true');
    groups[n].forEach((y, i) => svgEl('rect', { x: i + 0.15, y: 0, width: 0.7, height: 1 }, marks));
    return el('div', { class: 'rare-step', 'data-step': n }, el('b', {}, word), el('span', {}, range), marks,
      el('span', { class: 'rare-count' }, String(groups[n].length)));
  }));
}

function placeName(fips) {
  return fips === STATEWIDE ? 'Missouri' : (names[fips] || 'this county');
}

function buildBlock(fips, record) {
  const { years, now, full, short, total } = record;
  const parts = [
    el('h3', {}, `How rare is this ${fips === STATEWIDE ? 'for' : 'in'} ${placeName(fips)}`),
    el('p', { class: 'rare-headline' }, `${short} ${now.year}: ${rankText(now)} ${full} since ${years[0].year}`,
      el('span', {}, ` (Palmer index ${signed(now.value)}, ${SCALE[now.step][0].toLowerCase()})`)),
    contextLine(record),
    el('div', { class: 'rare-head' }, el('b', {}, `Every ${full} since ${years[0].year}`),
      el('span', {}, `${total} years`)),
    barsFigure(record),
    el('p', { class: 'rare-read', 'aria-live': 'polite' }),
    classKey(),
    el('p', { class: 'rare-small' }, `One bar for each ${full}, colored like the map. Outlined: ${now.year}; dashed `
      + `line: its value. Shaded bands: dry, very dry and extremely dry on the Palmer scale.`),
    el('h4', {}, 'What the Palmer index means'),
    el('p', { class: 'rare-about' }, 'The Palmer index weighs temperature, precipitation and how much water soils hold. '
      + '0 is normal for the place; negative numbers are drier than normal and positive numbers wetter. -2 or lower '
      + 'is dry, -3 or lower very dry, -4 or lower extremely dry.'),
    el('div', { class: 'rare-head' }, el('b', {}, `Every ${full} on the scale`), el('span', {}, 'Years')),
    scaleRows(record),
  ];
  if (fips !== STATEWIDE) {
    const state = recordOf(STATEWIDE);
    if (state) {
      parts.push(el('p', { class: 'rare-small' }, `Missouri as a whole: ${signed(state.now.value)}, ${rankText(state.now)}.`));
    }
  }
  const droughts = pastDroughts(record);
  if (droughts.length) {
    parts.push(el('h4', {}, `${full} in past Missouri droughts`),
      ...droughts.map((y) => el('button', { type: 'button', class: 'rare-past', 'data-year': y.year,
        'aria-pressed': 'false', onclick: () => pickYear(y.year) }, `${short} ${y.year}`,
      el('span', {}, `${signed(y.value)}, ${rankText(y)}`))),
      el('p', { class: 'rare-small' }, `Statewide droughts since ${SINCE} at -3 or lower for 3 months or more that `
        + `included a ${full}${fips === STATEWIDE ? '' : `; the values are ${placeName(fips)}'s`}.`));
  }
  const node = el('section', { class: 'rare-extra', id: 'rare-extra', 'data-fips': fips,
    'aria-label': 'How rare is this: every year since 1895' }, ...parts);
  const plot = node.querySelector('.rare-plot');
  plot.setAttribute('aria-label', `${full} of each year. Arrow keys read a year`);
  plot.setAttribute('aria-valuemin', years[0].year);
  plot.setAttribute('aria-valuemax', now.year);
  return node;
}

// ------------------------------------------------------------------ on the page
function currentFips() {
  const county = ctx.state.county;
  return county && chart && chart.places[county] ? county : STATEWIDE;
}

function currentRecord() {
  return chart ? recordOf(currentFips()) : null;
}

// The right card's slot for feature blocks when the page has it; before that, a floating box of this module's own.
function host() {
  const slot = document.getElementById('data-extra');
  if (slot) {
    document.getElementById('rare-float')?.remove();
    return slot;
  }
  let float = document.getElementById('rare-float');
  if (!float) {
    float = el('div', { id: 'rare-float', class: 'rare-float' });
    document.body.append(float);
  }
  return float;
}

function removeBlock() {
  block?.remove();
  block = null;
  document.getElementById('rare-float')?.remove();
}

function draw() {
  if (!active || !chart || !classes) {
    return;
  }
  const fips = currentFips();
  if (block && block.isConnected && block.dataset.fips === fips) {
    return;
  }
  const record = recordOf(fips);
  removeBlock();
  picked = null;
  if (!record) {
    return;
  }
  block = buildBlock(fips, record);
  host().append(block);
  showYear(record, null, true);
}

function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./rare.css', import.meta.url).href;
  document.head.append(link);
}

function countyText({ kind, properties }) {
  const line = kind === 'county' && hoverLines ? hoverLines[properties.fips] : null;
  return line ? { title: properties.county_name, line } : null;
}

export function setup(context) {
  ctx = context;
  addStyleSheet();
  // A county picked or cleared while the view is on: the block follows it.
  ctx.state.subscribe((_, changed) => {
    if (changed.county) {
      draw();
    }
  });
  window.addEventListener('hashchange', () => draw());
}

export async function onView(viewKey, context) {
  ctx = context;
  active = context.active;
  if (!active) {
    context.setHoverText(null);
    removeBlock();
    return;
  }
  const info = context.meta.view_info[viewKey];
  const chartFile = (context.meta.chart_files || {})[(context.meta.chart_view_data || {})[viewKey]];
  // The same files the map view and the page's chart load, so this is no second download.
  const [file, palmer, places] = await Promise.all([context.data.optional(info.file),
    chartFile ? context.data.optional(chartFile) : null, context.data.optional('places.json')]);
  hoverLines = (file && file.hover) || {};
  classes = (file && file.classes) || null;
  chart = palmer && palmer.weeks && palmer.places ? palmer : null;
  Object.entries(places || {}).forEach(([fips, p]) => { names[fips] = p.county_name; });
  // The reader may have left the view while the files loaded.
  if (context.currentView() === viewKey) {
    context.setHoverText(countyText);
    draw();
  }
}
