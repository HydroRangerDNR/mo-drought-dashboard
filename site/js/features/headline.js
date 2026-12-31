// The headline of the story card for each map view: the big line, the short line above it (place, view and date) and
// the line under it follow the view and the place the reader picked, so "everything on the page follows what you
// select" (the approved 1A v4 mockup). Without this module the headline is the place's Drought Monitor headline
// (places.json hero_html) in every view.
//
// Every number is read from the data files the page already loads: the right card's numbers (panels.json, so the
// headline and the card never disagree), the legend titles for the dates (legend.json), the view files under
// data/views/, the streamgages and wells (gages.geojson, wells.geojson), the River DroughtCast weeks (chart.json) and
// the county shapes (counties.geojson). The rows of panels.json are found by their labels (rowValue below), so a label
// this file reads must keep its words when the pipeline changes a view's numbers. A place with no value in a view says
// so; it never falls back to the Drought Monitor's headline, which is about another dataset.
// The Drought Monitor view keeps the pipeline's headline for this week: it is the notebook's own wording. While the
// look-back (playback.js) shows a past week, that headline is the week's, as in the v4 mockup: "23% of Missouri was in
// drought" (or the county's category), from dm_weekly.json.
// The paragraph under the headline is not written here: it is the view's own (panels.json take_html, drawn by
// panels.js), and it does not repeat this headline.
//
// How it hooks in: panels.js draws the pipeline headline into #hero when the place changes; this module subscribes
// to the page state after it (modules start last, so their listeners run after the page's own) and redraws #hero for
// the view. The box has the same three-line structure as the pipeline's, so layout.css and print.js treat it alike.

import { isMissing } from '../text.js';

const NEUTRAL = '#E3EAF2';          // the pipeline's hero color when a place has no class color (panels.js)
const DARK_TEXT = '#14284A';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
const SHORT_DATE = /\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{1,2}(?:-\d{1,2})?\b/g;
const DROUGHT_CLASSES = ['moderate', 'severe', 'extreme'];   // River DroughtCast classes that count as drought
const SAMPLE_POINTS = 3000;         // grid points over a county's box when a map's share in the county is estimated

// The words of the short line above the headline, by view (the date comes from the legend title).
const KICKER = {
  soil: 'Soil moisture', pdsi: 'Palmer index', eddi: 'Evaporative demand', rare: 'How rare is this',
  plan: 'Plan indices', reports: 'Condition reports', p30: 'Rain, last 30 days', r7: 'Rain, last 7 days',
  d120: 'Rain, last 120 days', qpf: 'Rain forecast', flow: 'Streamflow', dcast: 'Drought forecast',
  res: 'Reservoirs', wlvl: 'Well levels', wtr: 'Well trends', c610p: 'Precipitation outlook',
  c814p: 'Precipitation outlook', c610t: 'Temperature outlook', c814t: 'Temperature outlook', haz: 'Hazards outlook',
};

let ctx = null;
let drawn = 0;            // counts redraws, so a slow file load never draws over a newer state
let shownWeek = null;     // the River DroughtCast week the headline shows
let pastWeek = null;      // the past Drought Monitor week on the map (ISO date, from playback.js's 'dd:week'), or null
let thisWeekHtml = '';    // while a past week is shown: this week's headline, which print.js prints with this week's map

// ---------------------------------------------------------------------------------------------- words

const cap1 = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const low1 = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const plural = (n, word, many = `${word}s`) => `${n} ${n === 1 ? word : many}`;

// "1 of 3 streamgages is below normal", "2 of 3 streamgages are below normal", "1 of 1 well is below normal".
function countOf(part, whole, word, what) {
  const verb = part === 1 || whole === 1 ? 'is' : 'are';
  return `${part} of ${plural(whole, word)} ${verb} ${what}`;
}

// "2027-01-05" -> "Jan 5".
function isoDay(iso) {
  const [, m, d] = iso.split('-').map(Number);
  return `${MONTHS[m - 1]} ${d}`;
}

// ---------------------------------------------------------------------------------------------- reading the data

// The rows of a place's numbers in a view (panels.json), as the reader sees them in the right card: every table row
// of two cells as { label, value, heading }, where heading is the small heading above its table ("Precipitation,
// chance vs normal"), and the plain text lines of the panel (texts).
function panelOf(files, fips, view) {
  const panel = ((files.panels || {})[fips] || {})[view];
  if (!panel || !panel.nums_html) {
    return null;
  }
  const doc = new DOMParser().parseFromString(`<div>${panel.nums_html}</div>`, 'text/html');
  const rows = [];
  const texts = [];
  let heading = '';
  doc.body.querySelectorAll('div, tr').forEach((el) => {
    if (el.tagName === 'DIV' && el.children.length === 0 && !el.closest('td')) {
      heading = el.textContent.trim();
      texts.push(heading);
    } else if (el.tagName === 'TR' && el.children.length === 2) {
      rows.push({ label: el.cells[0].textContent.trim(), value: el.cells[1].textContent.trim(), heading });
    }
  });
  return { rows, texts };
}

// A value the pipeline marks as missing reads "Not available".
const hasValue = (text) => !isMissing(text) && !/^not available$/i.test(text.trim());

// The value of the first row whose label matches, with the label's match; null when there is none, or no value today.
function rowValue(panel, pattern) {
  const row = panel && panel.rows.find((r) => pattern.test(r.label));
  return row && hasValue(row.value) ? { value: row.value, match: row.label.match(pattern) } : null;
}

// A legend's title line, split into its name and its gray part ("Evaporative demand", "Percentile, 2 weeks to Dec
// 25"). The legend HTML is the pipeline's; its first two spans carry them.
function legendHead(files, view) {
  const html = (files.legend || {})[view];
  if (!html) {
    return { title: '', sub: '' };
  }
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const spans = doc.body.querySelectorAll('div:first-child > span');
  const text = (el) => (el ? el.textContent.replace(/^\s*·\s*/, '').trim() : '');
  return { title: text(spans[0]), sub: text(spans[1]) };
}

// The date of a view for the short line: the last day named in its legend title ("Dec 29"), else a month and year
// ("November 2026"), else nothing.
function viewDate(files, view) {
  const { title, sub } = legendHead(files, view);
  const days = `${title} ${sub}`.match(SHORT_DATE);
  if (days) {
    return days[days.length - 1];
  }
  const month = `${title} ${sub}`.match(new RegExp(`\\b(${MONTH_NAMES.join('|')}) \\d{4}\\b`));
  return month ? month[0] : '';
}

// The place's name as the page writes it ("Missouri", "Howell County", "St. Louis City").
function placeName(files, fips) {
  const place = (files.places || {})[fips];
  return (place && (place.county_name || place.county)) || 'Missouri';
}

// ---------------------------------------------------------------------------------------------- map shares

// Area of a ring of [longitude, latitude] points on the sphere, in square radians (the formula of d3-geo and turf:
// the sum of (lon2 - lon1)(2 + sin lat1 + sin lat2) / 2). Only shares are used, so the units cancel.
function ringArea(ring) {
  const rad = Math.PI / 180;
  let sum = 0;
  for (let i = 0; i < ring.length - 1; i += 1) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[i + 1];
    sum += (x2 - x1) * rad * (2 + Math.sin(y1 * rad) + Math.sin(y2 * rad));
  }
  return Math.abs(sum / 2);
}

// The polygons of a Polygon or MultiPolygon geometry, as lists of rings.
function polygonsOf(geometry) {
  if (!geometry) {
    return [];
  }
  return geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.type === 'MultiPolygon' ? geometry.coordinates : [];
}

function featureArea(feature) {
  return polygonsOf(feature.geometry).reduce((total, rings) => total + ringArea(rings[0])
    - rings.slice(1).reduce((holes, ring) => holes + ringArea(ring), 0), 0);
}

// Whether a point is inside a polygon with holes (even-odd rule over all its rings).
function insideRings(rings, x, y) {
  let inside = false;
  rings.forEach((ring) => {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
      const [xi, yi] = ring[i];
      const [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) {
        inside = !inside;
      }
    }
  });
  return inside;
}

function boxOf(geometry) {
  const box = [Infinity, Infinity, -Infinity, -Infinity];
  polygonsOf(geometry).forEach((rings) => rings[0].forEach(([x, y]) => {
    box[0] = Math.min(box[0], x); box[1] = Math.min(box[1], y);
    box[2] = Math.max(box[2], x); box[3] = Math.max(box[3], y);
  }));
  return box;
}

const inBox = (box, x, y) => x >= box[0] && x <= box[2] && y >= box[1] && y <= box[3];
const insideGeometry = (geometry, box, x, y) => inBox(box, x, y)
  && polygonsOf(geometry).some((rings) => insideRings(rings, x, y));

// Share (0 to 1) of a view's mapped area whose feature passes `pick`: over the whole map exactly (statewide), or
// within one county estimated on a grid of points (the view's shapes are not cut at county lines). Null when the map
// has no area there.
function mapShare(view, pick, county) {
  const features = (view && view.features) || [];
  if (!county) {
    let all = 0;
    let picked = 0;
    features.forEach((f) => {
      const area = featureArea(f);
      all += area;
      picked += pick(f.properties) ? area : 0;
    });
    return all > 0 ? picked / all : null;
  }
  const shapes = features.map((f) => ({ f, box: boxOf(f.geometry) }));
  const box = boxOf(county.geometry);
  const wide = (box[2] - box[0]) * Math.cos(((box[1] + box[3]) / 2) * (Math.PI / 180));
  const tall = box[3] - box[1];
  const step = Math.sqrt((wide * tall) / SAMPLE_POINTS);
  const across = Math.max(1, Math.round(wide / step));
  const down = Math.max(1, Math.round(tall / step));
  let all = 0;
  let picked = 0;
  for (let i = 0; i < across; i += 1) {
    for (let j = 0; j < down; j += 1) {
      const x = box[0] + ((i + 0.5) / across) * (box[2] - box[0]);
      const y = box[1] + ((j + 0.5) / down) * tall;
      const hit = insideGeometry(county.geometry, box, x, y)
        && shapes.find((s) => insideGeometry(s.f.geometry, s.box, x, y));
      if (hit) {
        all += 1;
        picked += pick(hit.f.properties) ? 1 : 0;
      }
    }
  }
  return all > 0 ? picked / all : null;
}

// ---------------------------------------------------------------------------------------------- the views
// Each takes the place ({ fips, statewide, name, panel, files }) and returns { head, sub } (and optionally color, the
// bar beside the headline), or null when the place has no value in the view. They may be async (a view file to load).
const noValue = (p) => ({ head: `No value for ${p.name} today`, sub: 'Sources, in the menu, has the state of each dataset' });

function soil(p) {
  if (p.statewide) {
    const row = rowValue(p.panel, /^Soil moisture driest 10%/);
    const n = row ? parseInt(row.value, 10) : NaN;
    return Number.isFinite(n) ? { head: `Soil is in its driest 10% in ${plural(n, 'county', 'counties')}`,
      sub: 'For the time of year, 0-100 cm deep' } : null;
  }
  const row = rowValue(p.panel, /^Soil moisture, 0-100 cm/);
  return row ? { head: `Soil moisture is in the ${row.value}`, sub: 'For the time of year, 0-100 cm deep. Lower is drier' }
    : null;
}

// "Palmer index, November, state average" (statewide) or "Palmer index, November (monthly)" (a county).
function pdsi(p) {
  const row = rowValue(p.panel, p.statewide ? /^Palmer index, (\w+), state average/ : /^Palmer index, (\w+) \(monthly\)/);
  if (!row) {
    return null;
  }
  const [number, ...words] = row.value.split(', ');
  const mapDate = viewDate(p.files, 'pdsi');
  const how = cap1(words.join(', ')) + (p.statewide ? ', state average' : '');
  return { head: `Palmer index was ${number} in ${row.match[1]}`, sub: mapDate ? `${how}. The map is newer: ${mapDate}` : how };
}

// Evaporative demand at the 80th percentile or higher: classes 0 to 3 of the view (Top 2%, 95th-98th, 90th-95th,
// 80th-90th; legend.json eddi).
async function eddi(p) {
  const view = await ctx.data.optional('views/eddi.geojson');
  const county = p.statewide ? null : p.county;
  if (!view || (!p.statewide && !county)) {
    return null;
  }
  const share = mapShare(view, (props) => props.cls <= 3, county);
  if (share === null) {
    return null;
  }
  const weeks = (legendHead(p.files, 'eddi').sub.match(/\d+ weeks? to \w+ \d+/) || [''])[0];
  return { head: `${Math.round(share * 100)}% of ${p.name} has high evaporative demand`,
    sub: `80th percentile or higher${weeks ? `, ${weeks}` : ''}` };
}

// The rain views read the right card's own rows, so the headline and the card show the same number.
function rainUntil(p) {
  return low1(legendHead(p.files, p.view).sub || '');
}

function rainSub(p, period) {
  return [period, p.statewide ? 'county average' : '', rainUntil(p)].filter(Boolean).join(', ');
}

function p30(p) {
  const row = rowValue(p.panel, /^Last 30 days, % of normal/);
  return row ? { head: `Rain was ${row.value} of normal`, sub: cap1(rainSub(p, 'last 30 days')) } : null;
}

function r7(p) {
  const row = rowValue(p.panel, /^Last 7 days/);
  const amount = row && (row.value === '0.00 in' ? 'No measurable rain' : `${row.value} of rain`);
  return row ? { head: `${amount} in the last 7 days`, sub: cap1(rainSub(p, '')) } : null;
}

function d120(p) {
  const row = rowValue(p.panel, /^Last 120 days vs normal/);
  return row ? { head: `Rain was ${low1(row.value)}`, sub: cap1(rainSub(p, 'last 120 days')) } : null;
}

function qpf(p) {
  const row = rowValue(p.panel, /^Next 7 days, forecast issued (.+)$/);
  return row ? { head: `${cap1(row.value)} of rain expected`,
    sub: `Next 7 days${p.statewide ? ', county average' : ''}, forecast issued ${row.match[1]}` } : null;
}

// Streamgages and wells: below normal is "Below normal" or "Much below normal"; "Not ranked" (or no class) is left out.
const isBelow = (cls) => /below normal/i.test(cls || '');
const isRanked = (cls) => Boolean(cls) && cls !== 'Not ranked';

// "For the date, 1 much below normal, 1 not ranked".
function countySub(much, unranked) {
  return ['For the date', much ? `${much} much below normal` : '', unranked ? `${unranked} not ranked` : '']
    .filter(Boolean).join(', ');
}

async function sites(file, p) {
  const all = await ctx.data.optional(file);
  if (!all) {
    return null;
  }
  return all.features.map((f) => f.properties).filter((s) => p.statewide || s.fips === p.fips);
}

async function flow(p) {
  const gages = await sites('gages.geojson', p);
  if (!gages) {
    return null;
  }
  if (!gages.length) {
    return { head: `No streamgage in ${p.name}`, sub: 'Streamgages in neighboring counties are on the map' };
  }
  const ranked = gages.filter((g) => isRanked(g.flow_class));
  const below = ranked.filter((g) => isBelow(g.flow_class)).length;
  const much = ranked.filter((g) => g.flow_class === 'Much below normal').length;
  if (!ranked.length) {
    return { head: `${plural(gages.length, 'streamgage')}, none ranked`, sub: 'Too short a record to compare with normal' };
  }
  if (p.statewide) {
    return { head: `${Math.round((below / ranked.length) * 100)}% of streamgages are below normal`,
      sub: `${below} of ${ranked.length} ranked streamgages, ${much} much below normal` };
  }
  // A county counts all its streamgages, as the paragraph under the headline does; the unranked ones are named.
  return { head: countOf(below, gages.length, 'streamgage', 'below normal'), sub: countySub(much, gages.length - ranked.length) };
}

async function wlvl(p) {
  const wells = await sites('wells.geojson', p);
  if (!wells) {
    return null;
  }
  if (!wells.length) {
    return { head: `No monitoring well in ${p.name}`, sub: 'Wells in neighboring counties are on the map' };
  }
  const ranked = wells.filter((w) => isRanked(w.level_class));
  const below = ranked.filter((w) => isBelow(w.level_class)).length;
  const much = ranked.filter((w) => w.level_class === 'Much below normal').length;
  if (!ranked.length) {
    return { head: `${plural(wells.length, 'well')}, none ranked`, sub: 'Too short a record to compare with normal' };
  }
  if (p.statewide) {
    return { head: `${below} of ${ranked.length} ranked wells are below normal`, sub: `For the date, ${much} much below normal` };
  }
  return { head: countOf(below, wells.length, 'well', 'below normal'), sub: countySub(much, wells.length - ranked.length) };
}

async function wtr(p) {
  const wells = await sites('wells.geojson', p);
  if (!wells) {
    return null;
  }
  if (!wells.length) {
    return { head: `No monitoring well in ${p.name}`, sub: 'Wells in neighboring counties are on the map' };
  }
  const count = (name) => wells.filter((w) => w.trend_class === name).length;
  const rising = count('Rising');
  const steady = count('Steady');
  const unknown = wells.length - rising - steady - count('Falling');
  const rest = [steady ? `${steady} steady` : '', unknown ? `${unknown} without enough data` : ''].filter(Boolean);
  return { head: `${plural(rising, 'well')} ${rising === 1 ? 'is' : 'are'} rising, ${count('Falling')} falling`,
    sub: ['30-day trend', ...rest].join(', ') };
}

// The River DroughtCast week the map shows (droughtcast.js keeps it in the address as week=1..13; week 1 otherwise).
function dcastWeek(weeks) {
  const n = Number(ctx.state.param('week'));
  return Number.isInteger(n) && n >= 1 && n <= weeks ? n : 1;
}

async function dcast(p) {
  const [view, chart] = await Promise.all([ctx.data.optional('views/dcast.geojson'), ctx.data.optional('chart.json')]);
  const weeks = chart && chart.dcast && chart.dcast.weeks;
  if (!view || !weeks) {
    return null;
  }
  const n = dcastWeek(weeks.length);
  shownWeek = n;
  const issued = (legendHead(p.files, 'dcast').sub.match(SHORT_DATE) || [''])[0];
  const when = `Week ${n}, ${isoDay(weeks[n - 1])}${issued ? `. USGS forecast issued ${issued}` : ''}`;
  const gages = view.features.map((f) => f.properties)
    .filter((g) => (p.statewide || g.fips === p.fips) && g[`cls_w${n}`]);
  if (!gages.length) {
    return p.statewide ? null : { head: `No forecast streamgage in ${p.name}`,
      sub: 'Forecast streamgages in neighboring counties are on the map' };
  }
  const dry = gages.filter((g) => DROUGHT_CLASSES.includes(g[`cls_w${n}`])).length;
  return { head: `${dry} of ${plural(gages.length, 'streamgage')} ${dry === 1 || gages.length === 1 ? 'is' : 'are'} forecast in drought`,
    sub: when };
}

// Lakes: the hover line is "Reservoir · 5.2 ft below normal pool" ("Pool elevation ..." when a lake has no normal pool
// to compare with). The list is statewide; a county with a lake on the list gets that lake's line.
async function res(p) {
  const view = await ctx.data.optional('views/res.geojson');
  if (!view) {
    return null;
  }
  const lakes = view.features.map((f) => ({ ...f.properties, how: (f.properties.hover_line || '').split(' · ').pop() }));
  const compared = lakes.filter((l) => /normal pool/.test(l.how));
  const below = compared.filter((l) => /below normal pool/.test(l.how)).length;
  const statewide = `${below} of ${compared.length} lakes are below normal pool`;
  const source = legendHead(p.files, 'res').sub;
  if (p.statewide) {
    return { head: statewide, sub: source };
  }
  const mine = lakes.find((l) => l.fips === p.fips);
  if (mine) {
    return { head: /normal pool/.test(mine.how) ? `${mine.name} is ${mine.how}` : `${mine.name}: ${low1(mine.how)}`,
      sub: `Statewide, ${low1(statewide)}` };
  }
  return { head: statewide, sub: `Statewide list. No lake on it is in ${p.name}` };
}

// Phases come from views/plan.json: classes [[color, "Phase 4 Emergency"], ...] and the phase of each county.
const phaseName = (cls) => cls[1].replace(/^(Phase \d) (.+)$/, '$1 ($2)');

async function plan(p) {
  const view = await ctx.data.optional('views/plan.json');
  if (!view || !view.classes || !view.fips) {
    return null;
  }
  if (p.statewide) {
    const phases = Object.values(view.fips).filter((n) => Number.isInteger(n));
    const top = Math.max(...phases);
    const atTop = phases.filter((n) => n === top).length;
    return { head: `Indices point to Phase 1 or higher in ${phases.filter((n) => n >= 1).length} of ${phases.length} counties`,
      sub: `Highest: ${phaseName(view.classes[top])} in ${plural(atTop, 'county', 'counties')}` };
  }
  const phase = view.fips[p.fips];
  if (!Number.isInteger(phase)) {
    return null;
  }
  // The hover line ends with "2 of 3 primary indices": how many of the indices with a value point to this phase.
  const agree = ((view.hover || {})[p.fips] || '').match(/(\d+) of (\d+) primary indices/);
  const color = view.classes[phase][0];
  return { head: `Indices point to ${phaseName(view.classes[phase])}`,
    sub: agree ? `${agree[1]} of ${agree[2]} primary indices with a value point to Phase ${phase}` : 'Middle phase of the primary indices',
    color: color === '#FFFFFF' ? NEUTRAL : color };
}

// "-2.98, 12th driest": the statewide rank is in the right card; a county's is the view's hover line.
async function rare(p) {
  const row = rowValue(p.panel, /^Palmer index, \w+ \d{4}/);
  const [number, rank] = row ? row.value.split(', ') : [];
  const { title, sub } = legendHead(p.files, 'rare');
  const month = (title.match(new RegExp(`\\b(${MONTH_NAMES.join('|')})\\b`)) || [''])[0];
  const since = (sub.match(/since \d{4}/) || [''])[0];
  const by = number ? `By Palmer index: ${number}` : 'By Palmer index';
  if (p.statewide) {
    return rank && month && since ? { head: `${cap1(rank)} ${month} ${since}`, sub: by } : null;
  }
  const view = await ctx.data.optional('views/rare.json');
  const hover = view && view.hover && view.hover[p.fips];
  if (!hover) {
    return null;
  }
  const cls = view.classes[view.fips[p.fips]];
  return { head: hover, sub: by, color: cls ? cls[0] : NEUTRAL };
}

async function reports(p) {
  const view = await ctx.data.optional('views/reports.geojson');
  if (!view) {
    return null;
  }
  const mine = view.features.map((f) => f.properties).filter((r) => p.statewide || r.fips === p.fips);
  if (!mine.length) {
    return { head: 'No condition reports in the last 60 days', sub: 'Reports from other counties are on the map' };
  }
  const dry = mine.filter((r) => /\bdry$/i.test((r.hover_line || '').split(' · ').pop())).length;
  const newest = newestDay(mine.map((r) => ((r.kind_label || '').match(SHORT_DATE) || [])[0]).filter(Boolean));
  const says = dry === 0 ? 'No report describes' : `${dry} ${dry === 1 ? 'describes' : 'describe'}`;
  return { head: `${plural(mine.length, 'condition report')} in the last 60 days`,
    sub: `${says} dry conditions${newest ? `. Newest ${newest}` : ''}` };
}

// The latest of days like "Dec 29" and "Nov 30" within the last 60 days: a month after this run's month belongs to
// last year (in January, "Dec 5" is older than "Jan 3").
function newestDay(days) {
  const run = new Date(ctx.meta.run_started || Date.now());
  const order = (day) => {
    const [mon, d] = day.split(' ');
    const m = MONTHS.indexOf(mon);
    return (m > run.getMonth() ? m - 12 : m) * 40 + Number(d);
  };
  return days.length ? days.reduce((a, b) => (order(b) > order(a) ? b : a)) : '';
}

// The outlooks: the right card lists each period under "Precipitation, ..." or "Temperature, ..." as "Jan 4-8 |
// Likely wetter (50-60% chance of above normal)". The view's period is in its legend title.
function outlook(kind) {
  return (p) => {
    const period = (legendHead(p.files, p.view).title.match(SHORT_DATE) || [''])[0];
    const row = p.panel && p.panel.rows.find((r) => r.heading.startsWith(kind) && r.label === period);
    if (!period || !row || !hasValue(row.value)) {
      return null;
    }
    const [word, chance] = row.value.split(/ \((.*)\)$/);
    const where = p.statewide ? `${kind}, most counties` : kind;
    return { head: `${word}, ${period}`, sub: chance ? `${where}. ${cap1(chance)}` : where };
  };
}

// Hazards: statewide "29 counties: drought risk area (...)"; a county "Drought risk area (...)" or "Not in a drought
// risk area". The risk area is a forecast, not a Drought Monitor category.
function haz(p) {
  const period = (legendHead(p.files, 'haz').title.match(SHORT_DATE) || [''])[0];
  const sub = `${period ? `Forecast for ${period}. ` : ''}Not a Drought Monitor category`;
  const texts = (p.panel && p.panel.texts) || [];
  if (p.statewide) {
    const line = texts.map((t) => t.match(/^(\d+) count(?:y|ies): drought risk area/)).find(Boolean);
    if (!line) {
      return null;
    }
    const n = Number(line[1]);
    return { head: `${plural(n, 'county', 'counties')} ${n === 1 ? 'is' : 'are'} in a drought risk area`, sub };
  }
  if (texts.some((t) => /^Not in a drought risk area/.test(t))) {
    return { head: `${p.name} is not in a drought risk area`, sub };
  }
  if (texts.some((t) => /^Drought risk area/.test(t))) {
    return { head: `${p.name} is in a drought risk area`, sub };
  }
  return null;
}

const VIEWS = {
  soil, pdsi, eddi, rare, plan, reports, p30, r7, d120, qpf, flow, dcast, res, wlvl, wtr,
  c610p: outlook('Precipitation'), c814p: outlook('Precipitation'), c610t: outlook('Temperature'),
  c814t: outlook('Temperature'), haz,
};

// ---------------------------------------------------------------------------------------------- a past week
// The Drought Monitor headline for the past week the look-back shows, worded as in the v4 mockup; null when
// dm_weekly.json has no value for it (the pipeline's headline then stays).
async function pastWeekLine(p) {
  const weekly = await ctx.data.optional('dm_weekly.json');
  const index = weekly ? weekly.weeks.indexOf(pastWeek) : -1;
  if (index < 0) {
    return null;
  }
  const [y, m, d] = pastWeek.split('-').map(Number);
  const date = `${MONTHS[m - 1]} ${d}, ${y}`;
  const kicker = `${p.name} · U.S. Drought Monitor, ${MONTHS[m - 1]} ${d}`;
  if (p.statewide) {
    const share = weekly.state_in_drought[index];
    return Number.isFinite(share) ? { kicker, head: `${Math.round(share)}% of Missouri was in drought`,
      sub: `Week of ${date}. Each county shows the worst category that, with anything worse, covers 10% or more of it` }
      : null;
  }
  // The county's worst category that week by the 10% rule: 0 to 4 (D0 to D4), -1 for none.
  const worst = (weekly.county_worst[p.fips] || [])[index];
  if (!Number.isInteger(worst)) {
    return null;
  }
  return { kicker, head: worst >= 0 ? weekly.names[worst] : 'No drought', sub: `Week of ${date}` };
}

// ---------------------------------------------------------------------------------------------- drawing

// The pipeline's own headline for the place, drawn as panels.js draws it (the Drought Monitor view, and a view this file
// does not know).
function drawPipelineHero(hero, place) {
  if (!place || !place.hero_html) {
    return;   // panels.js has drawn its "no data" sentence; leave it
  }
  const box = document.createElement('div');
  box.className = 'hero-box';
  box.style.background = place.hero_bg || NEUTRAL;
  box.style.color = place.hero_fg || '';
  box.style.setProperty('--hero-color', place.hero_bg || NEUTRAL);
  box.innerHTML = place.hero_html;
  box.dataset.headline = 'pipeline';
  hero.replaceChildren(box);
}

// The text with each date ("Dec 31", "6 AM Dec 31", "Jan 5-9") and range ("5th-10th", "33-40%") whole on one line, so a narrow
// card never leaves "31" or "10th" alone on the next one.
const KEEP_WHOLE = new RegExp(`((?:\\b\\d{1,2} [AP]M )?${SHORT_DATE.source}|\\b\\d+(?:st|nd|rd|th)?-\\d+(?:st|nd|rd|th|%))`);

function wholePieces(text) {
  return text.split(KEEP_WHOLE).map((piece, i) => {
    if (i % 2 === 0) {
      return piece;
    }
    const whole = document.createElement('span');
    whole.className = 'nowrap';
    whole.textContent = piece;
    return whole;
  });
}

// The view's headline in the same three lines as the pipeline's (kicker, headline, subline), with the pipeline's
// type sizes inline so the print page and the older rail layout show it as they show the pipeline's.
function drawViewHero(hero, kicker, line, view) {
  const box = document.createElement('div');
  box.className = 'hero-box';
  box.dataset.headline = view;
  const color = line.color || NEUTRAL;
  box.style.background = color;
  box.style.setProperty('--hero-color', color);
  const lines = document.createElement('div');
  lines.style.cssText = `color:${DARK_TEXT};line-height:1.15`;
  [[kicker, 'font-size:12.5px'], [line.head, 'font-size:20px;font-weight:700'], [line.sub, 'font-size:13.5px']]
    .forEach(([text, style]) => {
      const part = document.createElement('div');
      part.style.cssText = style;
      part.append(...wholePieces(text));
      lines.append(part);
    });
  box.append(lines);
  hero.replaceChildren(box);
}

async function loadFiles() {
  const [places, panels, legend, counties] = await Promise.all(
    ['places.json', 'panels.json', 'legend.json', 'counties.geojson'].map((path) => ctx.data.optional(path)),
  );
  return { places: places || {}, panels: panels || {}, legend: legend || {}, counties };
}

async function draw() {
  drawn += 1;
  const mine = drawn;
  const hero = document.getElementById('hero');
  if (!hero) {
    return;
  }
  const files = await loadFiles();
  const view = ctx.state.view;
  const fips = ctx.state.county;
  if (!files.places[fips]) {
    return;   // no places.json: panels.js shows its "no data" sentence, which stays (the place has no name to show)
  }
  const statewide = ctx.state.statewide;
  const lookingBack = view === 'dm' && pastWeek;
  const build = lookingBack ? pastWeekLine : VIEWS[view];
  let line = null;
  if (build) {
    const county = statewide || !files.counties ? null
      : files.counties.features.find((f) => f.properties.fips === fips) || null;
    const place = { view, fips, statewide, county, files, name: placeName(files, fips), panel: panelOf(files, fips, view) };
    try {
      line = await build(place);
    } catch (error) {
      console.warn(`The headline for the ${view} view could not be made.`, error);
    }
    line = line || (lookingBack ? null : noValue(place));
  }
  if (mine !== drawn) {
    return;   // the reader has moved on; a newer draw is under way
  }
  thisWeekHtml = '';
  if (!line || !line.head) {
    drawPipelineHero(hero, files.places[fips]);
    return;
  }
  if (lookingBack) {
    drawPipelineHero(hero, files.places[fips]);
    thisWeekHtml = hero.innerHTML;
    drawViewHero(hero, line.kicker, line, 'dm-past');
    return;
  }
  const date = viewDate(files, view);
  const kicker = `${placeName(files, fips)} · ${KICKER[view]}${date ? `, ${date}` : ''}`;
  drawViewHero(hero, kicker, line, view);
}

// The River DroughtCast week changes the address without an event (droughtcast.js sets it with replaceState), so on
// that view a click or key press checks whether the week moved.
function followDroughtCastWeek() {
  const check = () => {
    if (ctx.state.view === 'dcast' && shownWeek !== null && Number(ctx.state.param('week') || 1) !== shownWeek) {
      draw();
    }
  };
  ['click', 'input', 'keyup', 'pointerup'].forEach((type) => document.addEventListener(type, () => setTimeout(check, 0)));
}

// This week's headline while the look-back shows a past week (else null), so print.js can print it beside the printed
// map, which is always this week's.
export function thisWeekHeadline() {
  return thisWeekHtml || null;
}

export function setup(context) {
  ctx = context;
  ctx.state.subscribe(() => draw());
  window.addEventListener('dd:week', (event) => {
    pastWeek = event.detail.week;
    draw();
  });
  followDroughtCastWeek();
  return draw();
}
