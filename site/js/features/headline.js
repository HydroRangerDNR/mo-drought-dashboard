// The headline of the story card for each map view: the big line, the short line above it (place, view and date) and
// the line under it follow the view and the place the reader picked, so "everything on the page follows what you
// select" (the approved 1A v4 mockup). Without this module the headline is the place's Drought Monitor headline
// (places.json hero_html) in every view.
//
// Every number is read from the data files the page already loads: the right card's numbers (panels.json, so the
// headline and the card never disagree), the legend titles for the dates (legend.json), the view files under
// data/views/, the streamgages and wells (gages.geojson, wells.geojson), the counties of each lake (dock/res.json) and
// the River DroughtCast weeks (chart.json). The rows of panels.json are found by their labels (rowValue below), so a
// label this file reads must keep its words when the pipeline changes a view's numbers. A place with no value in a view
// says so; it never falls back to the Drought Monitor's headline, which is about another dataset.
// The big line is in everyday words ("Soil is drier than in 9 of 10 years"); the measure's own number or name is in the
// line under it.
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
// "Dec 29", a range ("Jan 5-9") or a range over the end of a month ("Jan 28-Feb 1"), as the pipeline writes them.
const MONTH = `(?:${MONTHS.join('|')})`;
const SHORT_DATE = new RegExp(`\\b${MONTH} \\d{1,2}(?:-(?:${MONTH} )?\\d{1,2})?\\b`, 'g');
const DROUGHT_CLASSES = ['moderate', 'severe', 'extreme'];   // River DroughtCast classes that count as drought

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

// ---------------------------------------------------------------------------------------------- the views
// Each takes the place ({ view, fips, statewide, name, panel, files }) and returns { head, sub } (and optionally color,
// the bar beside the headline, and date, when the short line's date is not the legend's), or null when the place has no
// value in the view. They may be async (a view file to load).
const noValue = (p) => ({ head: `No value for ${p.name} today`, sub: 'Sources, in the menu, has the state of each dataset' });

// A county's soil class (the middle of its map cells, as the right card's row gives it) -> in how many years the soil was
// wetter or drier on this date: the near end of the class, so "5th-10th percentile" is "drier than in 9 of 10 years".
const SOIL_SAID = {
  '0-2nd': 'drier than in 98 of 100 years', '2nd-5th': 'drier than in 95 of 100 years',
  '5th-10th': 'drier than in 9 of 10 years', '10th-20th': 'drier than in 8 of 10 years',
  '20th-30th': 'drier than in 7 of 10 years', '30th-70th': 'near normal',
  '70th-80th': 'wetter than in 7 of 10 years', '80th-90th': 'wetter than in 8 of 10 years',
  '90th-95th': 'wetter than in 9 of 10 years', '95th-98th': 'wetter than in 95 of 100 years',
  '98th-100th': 'wetter than in 98 of 100 years',
};
const SOIL_WHAT = 'Top 3 feet of ground, for the date';

function soil(p) {
  if (p.statewide) {
    const row = rowValue(p.panel, /^Soil moisture driest 10%/);
    const n = row ? parseInt(row.value, 10) : NaN;
    return Number.isFinite(n) ? { head: `Soil is in its driest 10% in ${plural(n, 'county', 'counties')}`, sub: SOIL_WHAT }
      : null;
  }
  const row = rowValue(p.panel, /^Soil moisture, 0-100 cm/);
  const said = row && SOIL_SAID[row.value.replace(/ percentile.*$/, '')];
  return said ? { head: `Soil is ${said}`, sub: SOIL_WHAT } : null;
}

// "Palmer index, November, state average" (statewide) or "Palmer index, November (monthly)" (a county). The card's value
// is a month's, and the map is newer (its legend has its date), so the short line above names no date here.
function pdsi(p) {
  const row = rowValue(p.panel, p.statewide ? /^Palmer index, (\w+), state average/ : /^Palmer index, (\w+) \(monthly\)/);
  if (!row) {
    return null;
  }
  const [number, words] = row.value.split(/, (.+)$/);
  return { head: `${cap1(words)} in ${row.match[1]}`, date: '',
    sub: `${p.statewide ? 'State average:' : 'Palmer index'} ${number}. 0 is normal` };
}

// Evaporative demand: a county by its average, which the right card, the paragraph and the chart give too ("thirstier than
// 92 of 100 years", or "less thirsty than 84 of 100 years" in the map's lowest class); the state by its counties in the
// map's high classes, the 80th percentile and up.
const HIGH_DEMAND = 80;

function eddi(p) {
  const weeks = (legendHead(p.files, 'eddi').sub.match(/\d+ weeks? to \w+ \d+/) || [''])[0];
  const during = weeks ? `, ${weeks}` : '';
  if (p.statewide) {
    const row = rowValue(p.panel, /^Counties with high demand/);
    return row ? { head: row.value.startsWith('0 ') ? 'No county has unusually thirsty air' : `Thirsty air in ${row.value} counties`,
      sub: `High evaporative demand for the season${during}` } : null;
  }
  const row = rowValue(p.panel, /^Past 2 weeks, county average/);
  const [, way, years] = (row && row.value.match(/^(thirstier|less thirsty) than (\d+) of 100 years/)) || [];
  if (!way) {
    return null;
  }
  const head = way === 'less thirsty' ? 'The air is less thirsty than usual'
    : Number(years) >= HIGH_DEMAND ? 'The air is unusually thirsty' : 'The air\'s thirst is near normal';
  return { head, sub: `${cap1(way)} than in ${years} of 100 years${during}` };
}

// The rain views read the right card's own rows, so the headline and the card show the same number.
function rainUntil(p) {
  return low1(legendHead(p.files, p.view).sub || '');
}

function rainSub(p, period) {
  return [p.statewide ? 'county average' : period, rainUntil(p)].filter(Boolean).join(', ');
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

// Streamgages and wells. A county with one site gets a sentence about it, and a count is never zero: "0 of 1 streamgages is
// below normal" would hide that the county's one river runs high. Below normal is "Below normal" or "Much below normal";
// "Not ranked" (or no class) is a site with too few past years to compare.
const allOf = (n, word) => (n === 2 ? `Both ${word}s` : `All ${n} ${word}s`);
const COMPARED = 'Against past years for the date';
const SHORT_RECORD = 'without enough past years to compare';

function standing(sites, key) {
  const ranked = sites.map((s) => s[key]).filter((cls) => cls && cls !== 'Not ranked');
  const count = (pattern) => ranked.filter((cls) => pattern.test(cls)).length;
  return { total: sites.length, ranked: ranked.length, below: count(/below normal/i), much: count(/^much below normal/i),
    above: count(/above normal/i) };
}

// Several sites of a county. normal(n): how n sites at normal are said.
function severalSites({ total, ranked, below, much, above }, word, normal) {
  const short = total - ranked;
  const say = (n, state) => (n === total ? `${allOf(n, word)} are ${state}` : countOf(n, total, word, state));
  const head = below ? say(below, much === below ? 'much below normal' : 'below normal')
    : say(ranked, above === ranked ? 'above normal' : normal(ranked) + (above ? ' or higher' : ''));
  const notes = [much && much < below ? `${much} of them much below normal` : '', short ? `${short} ${SHORT_RECORD}` : ''];
  return { head, sub: notes.filter(Boolean).join(', ') || COMPARED };
}

async function sites(file, p) {
  const all = await ctx.data.optional(file);
  if (!all) {
    return null;
  }
  return all.features.map((f) => f.properties).filter((s) => p.statewide || s.fips === p.fips);
}

// "Auxvasse Creek" of "Auxvasse Creek near Reform".
const riverOf = (gage) => gage.split(/ (?:at|near|above|below|ab|bl) /i)[0];

async function flow(p) {
  const gages = await sites('gages.geojson', p);
  if (!gages) {
    return null;
  }
  if (!gages.length) {
    return { head: `No streamgage in ${p.name}`, sub: 'Streamgages in neighboring counties are on the map' };
  }
  const count = standing(gages, 'flow_class');
  if (!count.ranked) {
    return { head: 'No normal flow to compare with here', sub: `${plural(gages.length, 'streamgage')} ${SHORT_RECORD}` };
  }
  if (p.statewide) {
    return { head: `${Math.round((count.below / count.ranked) * 100)}% of streamgages are below normal`,
      sub: `${count.below} of ${count.ranked} with enough past years to compare. ${count.much} much below normal` };
  }
  if (gages.length === 1) {
    const [{ site_name: name, flow_class: cls }] = gages;
    return { head: `${riverOf(name)} is ${cls === 'Normal' ? 'at a normal flow' : low1(cls)}`,
      sub: [name, viewDate(p.files, 'flow')].filter(Boolean).join(', ') };
  }
  return severalSites(count, 'streamgage', () => 'at normal flow');
}

const theOneWell = (p) => `${p.name.endsWith(' City') ? 'The city' : 'The county'}'s one well`;

// "Hermann 4 well, Dec 30" (some names already say "Well").
function wellAndDate(p, well, lead = '') {
  const name = /\bwell\b/i.test(well.site_name) ? well.site_name : `${well.site_name} well`;
  return [name, `${lead}${viewDate(p.files, p.view)}`.trim()].filter(Boolean).join(', ');
}

async function wlvl(p) {
  const wells = await sites('wells.geojson', p);
  if (!wells) {
    return null;
  }
  if (!wells.length) {
    return { head: `No monitoring well in ${p.name}`, sub: 'Wells in neighboring counties are on the map' };
  }
  const count = standing(wells, 'level_class');
  if (!count.ranked) {
    return { head: 'No normal level to compare with here', sub: `${plural(wells.length, 'well')} ${SHORT_RECORD}` };
  }
  if (p.statewide) {
    return { head: countOf(count.below, count.ranked, 'well', 'below normal'),
      sub: `Wells with enough past years to compare. ${count.much} much below normal` };
  }
  if (wells.length === 1) {
    const cls = wells[0].level_class;
    return { head: `${theOneWell(p)} is ${cls === 'Normal' ? 'in its normal range' : low1(cls)}`, sub: wellAndDate(p, wells[0]) };
  }
  return severalSites(count, 'well', (n) => `in ${n === 1 ? 'its' : 'their'} normal range`);
}

const TREND_SAID = { Rising: 'rising', Falling: 'falling', Steady: 'holding steady' };

async function wtr(p) {
  const wells = await sites('wells.geojson', p);
  if (!wells) {
    return null;
  }
  if (!wells.length) {
    return { head: `No monitoring well in ${p.name}`, sub: 'Wells in neighboring counties are on the map' };
  }
  if (wells.length === 1) {
    const said = TREND_SAID[wells[0].trend_class];
    return { head: said ? `${theOneWell(p)} is ${said}` : `No trend for ${low1(theOneWell(p))}`,
      sub: wellAndDate(p, wells[0], 'last 30 days to ') };
  }
  const number = (name) => wells.filter((w) => w.trend_class === name).length;
  const counts = Object.entries(TREND_SAID).map(([name, said]) => ({ n: number(name), said })).filter(({ n }) => n);
  const unknown = wells.length - counts.reduce((sum, { n }) => sum + n, 0);
  const [first, ...rest] = counts;
  const during = `Last 30 days to ${viewDate(p.files, 'wtr')}`;
  if (!first) {
    return { head: 'No trend for these wells', sub: `${during}, ${unknown} without enough data` };
  }
  // "All 3 wells are rising"; "2 wells are rising, 1 falling" with the steady ones in the line below; "2 of 3 wells are
  // holding steady" when nothing moves and one has no trend.
  const verb = first.n === 1 ? 'is' : 'are';
  const head = first.n === wells.length ? `${allOf(first.n, 'well')} are ${first.said}`
    : first.said === TREND_SAID.Steady ? countOf(first.n, wells.length, 'well', first.said)
      : `${plural(first.n, 'well')} ${verb} ${first.said}${rest[0] && rest[0].said === 'falling' ? `, ${rest[0].n} falling` : ''}`;
  const steady = first.said === TREND_SAID.Steady ? 0 : number('Steady');
  const others = [during, steady ? `${steady} steady` : '', unknown ? `${unknown} without enough data` : ''];
  return { head, sub: others.filter(Boolean).join(', ') };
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
  const when = `Week ${n} of ${weeks.length}${issued ? `. USGS forecast issued ${issued}` : ''}`;
  // The date is in the headline: it is that week's, and the chart and the paragraph below cover all the weeks.
  const day = isoDay(weeks[n - 1]);
  const here = view.features.map((f) => f.properties).filter((g) => p.statewide || g.fips === p.fips);
  if (!here.length) {
    return p.statewide ? null : { head: `No forecast streamgage in ${p.name}`,
      sub: `The ${view.features.length} forecast streamgages are on the map` };
  }
  const gages = here.filter((g) => g[`cls_w${n}`]);
  if (!gages.length) {
    return { head: `No forecast for ${day}`, sub: when };
  }
  const dry = gages.filter((g) => DROUGHT_CLASSES.includes(g[`cls_w${n}`])).length;
  if (here.length === 1) {
    return { head: `${riverOf(here[0].name)} is ${dry ? '' : 'not '}forecast in drought on ${day}`, sub: when };
  }
  return { head: dry ? `${countOf(dry, gages.length, 'streamgage', 'forecast in drought')} on ${day}`
    : `No streamgage here is forecast in drought on ${day}`, sub: when };
}

// Lakes: the hover line is "Reservoir · 5.2 ft below normal pool" ("Level 658.94 ft" for a lake that is not compared with
// a normal pool). A county gets its own lakes, the one with the most water there first: dock/res.json has every county a
// lake lies in, and the lake's point on the map is only its dam. The other counties get the statewide count.
async function res(p) {
  const [view, dock] = await Promise.all([ctx.data.optional('views/res.geojson'), ctx.data.optional('dock/res.json')]);
  if (!view) {
    return null;
  }
  const lakes = view.features.map((f) => ({ ...f.properties, how: (f.properties.hover_line || '').split(' · ').pop() }));
  const compared = lakes.filter((l) => /normal pool/.test(l.how));
  const below = compared.filter((l) => /below normal pool/.test(l.how)).length;
  const statewide = compared.length ? `${below} of ${compared.length} lakes are below normal pool` : 'Lake levels are not available today';
  if (p.statewide) {
    return { head: statewide, sub: legendHead(p.files, 'res').sub };
  }
  const own = (((dock && dock.counties) || {})[p.fips] || {}).lakes || [];
  const says = own.map((id) => lakes.find((l) => l.id === id)).filter(Boolean)
    .map((l) => (/normal pool/.test(l.how) ? `${l.name} is ${low1(l.how)}` : `${l.name}: ${low1(l.how)}`));
  if (says.length) {
    return { head: says[0], sub: says[1] || `Statewide, ${low1(statewide)}` };
  }
  return { head: statewide, sub: `Statewide. No lake on the map is in ${p.name}` };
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
      sub: `By the middle index. Highest: Phase ${top} in ${plural(atTop, 'county', 'counties')}` };
  }
  const phase = view.fips[p.fips];
  if (!Number.isInteger(phase)) {
    return null;
  }
  // The hover line ends with "2 of 3 primary indices": how many of the indices with a value point to this phase.
  const agree = ((view.hover || {})[p.fips] || '').match(/(\d+) of (\d+) primary indices/);
  const color = view.classes[phase][0];
  const alone = agree && agree[1] === '1' && agree[2] !== '1';   // the middle one of indices that all differ
  return { head: `Indices point to ${phaseName(view.classes[phase])}`,
    sub: alone ? `The middle of ${agree[2]} indices; the others point elsewhere`
      : agree ? `${agree[1]} of ${agree[2]} indices with a value agree` : 'Middle phase of the primary indices',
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

// Hazards: statewide "29 counties: drought risk area, ..." or "No counties in a drought risk area"; a county "Drought risk
// area for ...", "Drought risk area in part of the county ...", "Drought risk area at the edge of the county ..." or "Not
// in a drought risk area ...". The area marks places the Drought Monitor shows in severe drought (D2) or worse
// (pipeline/features/g_outlook.py).
function haz(p) {
  const period = (legendHead(p.files, 'haz').title.match(SHORT_DATE) || [''])[0];
  const sub = `Risk area${period ? ` for ${period}` : ''}: severe drought (D2) or worse`;
  const texts = (p.panel && p.panel.texts) || [];
  if (p.statewide) {
    if (texts.some((t) => /^No counties in a drought risk area/.test(t))) {
      return { head: 'No county is in a drought risk area', sub };
    }
    const line = texts.map((t) => t.match(/^(\d+) count(?:y|ies): drought risk area/)).find(Boolean);
    const n = line && Number(line[1]);
    return n ? { head: `${plural(n, 'county', 'counties')} ${n === 1 ? 'is' : 'are'} in a drought risk area`, sub } : null;
  }
  if (texts.some((t) => /^Not in a drought risk area/.test(t))) {
    return { head: `${p.name} is not in a drought risk area`, sub };
  }
  const inside = texts.find((t) => /^Drought risk area/.test(t));
  if (!inside) {
    return null;
  }
  const head = inside.includes('in part of') ? `Part of ${p.name} is in a drought risk area`
    : `${p.name} is ${inside.includes('at the edge of') ? 'at the edge of' : 'in'} a drought risk area`;
  return { head, sub };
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
  const kicker = box.querySelector(':scope > div > div');
  if (kicker) {
    kicker.replaceChildren(...kickerPieces(kicker.textContent));
  }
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

// The short line: the place, the dot, then the view and its date. With a county picked, the "All of Missouri" link shares
// the line with the place where height is short: a low window puts the rest on the next line (layout.css), and a phone
// leaves it out (mobile.css), because the legend's title under the headline says the same there.
function kickerPieces(text) {
  const [place, ...rest] = text.split(' · ');
  if (!rest.length) {
    return wholePieces(text);
  }
  const dot = document.createElement('span');
  dot.className = 'kicker-dot';
  dot.textContent = ' · ';
  const what = document.createElement('span');
  what.className = 'kicker-what';
  what.append(...wholePieces(rest.join(' · ')));
  return [place, dot, what];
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
      part.append(...(text === kicker ? kickerPieces(text) : wholePieces(text)));
      lines.append(part);
    });
  box.append(lines);
  hero.replaceChildren(box);
}

async function loadFiles() {
  const [places, panels, legend] = await Promise.all(
    ['places.json', 'panels.json', 'legend.json'].map((path) => ctx.data.optional(path)),
  );
  return { places: places || {}, panels: panels || {}, legend: legend || {} };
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
    const place = { view, fips, statewide, files, name: placeName(files, fips), panel: panelOf(files, fips, view) };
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
  const date = line.date ?? viewDate(files, view);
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
