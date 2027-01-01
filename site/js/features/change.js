// Better or worse (Drought topic): a map of how each county's Drought Monitor category changed since a past week the
// reader picks in the last 12 months (4 weeks ago at first). Each county is colored by how many categories its worst
// category (the dashboard's 10% rule: the worst category that, with anything worse, covers 10% or more of the county)
// moved between that week and the latest map. The weekly categories come from data/dm_weekly.json, the file the
// Drought Monitor playback uses, so the module needs nothing new from the daily job.
//
// The pipeline lists the page's map views, so a module cannot add a view of its own without it. "Better or worse" is
// therefore a mode of the Drought Monitor view: its own button sits with the map view buttons, it takes over the map
// (ctx.exclusive, like the playback and Compare), and the page link says so with change=YYYY-MM-DD (the start week).
// Picking any other view, Play, Compare or Esc ends it.
//
// Where it mounts (the page layout may or may not have these yet): the button in #views-row, else beside the
// sidebar's view buttons, else a fixed bar on the page; the card in #story-card, else a fixed card on the page; the
// numbers and the "changed most" lists in #data-extra, else at the end of the card. While the mode is on they take the
// place of the Drought Monitor's numbers, and the dock shows the mode's own chart without the look-back's buttons, so
// every part of the page is about the change (change.css hides the others).
import { dayText } from '../text.js';
import { setDockMode } from '../chart-panel.js';
import { fitLinkedMode } from '../map-select.js';
import {
  START_PARAM, PICK_EVENT, knownWeeks, startIndexOf, indexBack, weeksBack, categoryAt as categoryIn, stepsBetween,
} from '../dock/change.js';

const VIEW = 'dm';
const TOPIC = 'Drought';
const LAYER = 'change-fill';
const DM_LAYER = 'view-dm';          // the Drought Monitor view's shapes (map-views.js), hidden under the change map
const LIST_LENGTH = 5;
const DROUGHT = 1;                   // D1, the mildest category that counts as drought
const EXTREME = 3;                   // D3

// ColorBrewer BrBG (colorblind safe): blue-green for better, brown for worse, light gray for no change. A step is one
// category, counting "no drought" -> D0 -> D1 ... D4.
const CLASSES = [
  { key: 'much-better', label: 'Better by 2 or more', color: '#01665E', fits: (steps) => steps <= -2 },
  { key: 'better', label: 'Better by 1', color: '#80CDC1', fits: (steps) => steps === -1 },
  { key: 'same', label: 'No change', color: '#D9D9D9', fits: (steps) => steps === 0 },
  { key: 'worse', label: 'Worse by 1', color: '#DFC27D', fits: (steps) => steps === 1 },
  { key: 'much-worse', label: 'Worse by 2 or more', color: '#A6611A', fits: (steps) => steps >= 2 },
];
const NO_VALUE = 'Not available';     // a county with no category at the start week or now; it stays uncolored
const QUICK_PICKS = [['4 weeks', 4], ['12 weeks', 12], ['12 months', null]];   // null: the first week of the file

let ctx = null;
let weekly = null;      // dm_weekly.json: { weeks, county_worst: {fips: [category index, -1 or null per week]}, words }
let names = {};         // fips -> "Boone County"
let on = false;
let startIndex = 0;     // the picked start week, an index into weekly.weeks
let parts = null;       // { button, card, lists, picker, quick }
let hiddenDmLayer = false;

// ------------------------------------------------------------------ the numbers
function latestIndex() {
  return weekly.weeks.length - 1;
}

// A county's worst category in a week: -1 for no drought, 0 to 4 for D0 to D4, null for no value (as in the dock's
// chart).
function categoryAt(fips, index) {
  return categoryIn(weekly, fips, index);
}

// Categories moved from the start week to the latest map: negative is better, positive is worse, null is not known.
function stepsFor(fips) {
  return stepsBetween(weekly, fips, startIndex, latestIndex());
}

function classFor(steps) {
  return steps === null ? null : CLASSES.find((c) => c.fits(steps));
}

function allChanges() {
  return Object.keys(weekly.county_worst).map((fips) => ({ fips, name: names[fips] || fips, steps: stepsFor(fips) }));
}

function shortCode(category) {
  return category === null ? 'not available' : category >= 0 ? `D${category}` : 'none';
}

function categoryWords(category) {
  if (category === null) {
    return NO_VALUE;
  }
  if (category < 0) {
    return 'No drought';
  }
  return `D${category} ${weekly.words[category]}`;
}

function countiesText(n) {
  return n === 1 ? '1 county' : `${n} counties`;
}

// "In the last 4 weeks", "In the last 12 months", or "Since Mar 3, 2026" for any other start.
function periodText() {
  const back = weeksBack(weekly.weeks, startIndex);
  if (startIndex === 0) {
    return 'In the last 12 months';
  }
  if (back === 1) {
    return 'In the last week';
  }
  if (back <= 12) {
    return `In the last ${back} weeks`;
  }
  return `Since ${dayText(weekly.weeks[startIndex])}`;
}

// "In the last 4 weeks, 77 counties improved and none got worse".
function summaryText(improved, worse, period) {
  if (!improved && !worse) {
    return `${period}, no county changed category`;
  }
  const better = improved ? `${countiesText(improved)} improved` : 'no county improved';
  return `${period}, ${better} and ${worse ? worse : 'none'} got worse`;
}

function stepWords(steps) {
  if (steps === null) {
    return 'Change not available';
  }
  if (!steps) {
    return 'No change';
  }
  const n = Math.abs(steps);
  return `${n} ${n === 1 ? 'category' : 'categories'} ${steps < 0 ? 'better' : 'worse'}`;
}

// ------------------------------------------------------------------ small element helpers
function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) {
    el.className = className;
  }
  if (text !== undefined) {
    el.textContent = text;
  }
  return el;
}

function swatch(color) {
  const mark = element('span', 'change-swatch');
  mark.style.background = color;
  return mark;
}

function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./change.css', import.meta.url).href;
  document.head.append(link);
}

// A fixed-position wrapper on the page, for a slot the page layout does not have.
function fixedWrapper(className) {
  const wrap = element('div', `change-fixed ${className}`);
  document.body.append(wrap);
  return wrap;
}

// ------------------------------------------------------------------ the button
function makeButton() {
  const button = element('button', 'pill change-toggle', 'Better or worse');
  button.type = 'button';
  button.setAttribute('aria-pressed', 'false');
  button.title = 'Which counties got better or worse since a past week';
  button.addEventListener('click', () => (on ? turnOff() : turnOn()));
  return button;
}

// The button joins the map view buttons. The page may draw that row anew, so the button is put back whenever it is
// found missing (after every change of the page state).
function mountButton() {
  if (parts.button.isConnected && !parts.button.closest('.change-fixed')) {
    return;
  }
  const row = document.getElementById('views-row');
  const pills = document.getElementById('view-pills');
  if (row) {
    row.append(parts.button);
  } else if (pills) {
    let holder = document.getElementById('change-pill-row');
    if (!holder) {
      holder = element('div', 'pills pills-light change-pill-row');
      holder.id = 'change-pill-row';
      pills.after(holder);
    }
    holder.append(parts.button);
  } else if (!parts.button.isConnected) {
    fixedWrapper('change-fixed-button').append(parts.button);
  }
}

function showButton() {
  mountButton();
  parts.button.hidden = ctx.state.topic !== TOPIC;
  parts.button.setAttribute('aria-pressed', String(on));
}

// Another view button (or the Drought Monitor button itself) ends the mode. Capture phase, so it runs before the
// button's own click changes the view.
function watchOtherViewButtons() {
  document.addEventListener('click', (event) => {
    const button = event.target.closest('#views-row button, #view-pills button');
    if (on && button && button !== parts.button) {
      turnOff();
    }
  }, true);
}

// ------------------------------------------------------------------ the card
function makeCard() {
  const card = element('section', 'change-card');
  card.setAttribute('aria-label', 'Better or worse');
  card.setAttribute('aria-live', 'polite');
  card.hidden = true;
  return card;
}

// The card goes in the story card; without one, under the button in the sidebar (on a phone it floats over the map,
// change.css); without either, fixed on the page.
function mountCard() {
  const story = document.getElementById('story-card');
  const pillRow = document.getElementById('change-pill-row');
  if (story) {
    story.append(parts.card);
  } else if (pillRow) {
    const slot = element('div', 'change-slot');
    slot.append(parts.card);
    pillRow.after(slot);
  } else {
    fixedWrapper('change-fixed-card').append(parts.card);
  }
  const extra = document.getElementById('data-extra');
  parts.lists = element('div', 'change-lists');
  if (extra) {
    extra.append(parts.lists);
  }
  parts.listsInCard = !extra;
}

// The legend row under the map: the change classes in place of the Drought Monitor categories (change.css hides the
// page's own legend while the mode is on). Put back after each redraw, because the page rewrites that row.
function drawMapLegend() {
  const row = document.getElementById('legend');
  if (!row) {
    return;
  }
  let legend = row.querySelector('.change-map-legend');
  if (!legend) {
    legend = element('div', 'change-map-legend');
    row.append(legend);
  }
  const span = `${dayText(weekly.weeks[startIndex])} to ${dayText(weekly.weeks[latestIndex()])}`;
  const title = element('b', 'change-map-legend-title', `Better or worse, ${span}`);
  const keys = CLASSES.map((c) => {
    const key = element('span', 'change-map-legend-key');
    key.append(swatch(c.color), c.label);
    return key;
  });
  legend.replaceChildren(title, element('span', 'change-map-legend-what', 'Change in Drought Monitor category'), ...keys);
}

function removeMapLegend() {
  const legend = document.querySelector('#legend .change-map-legend');
  if (legend) {
    legend.remove();
  }
}

function makePicker() {
  const picker = element('select', 'change-picker');
  picker.setAttribute('aria-label', 'Start week of the comparison');
  for (let i = latestIndex() - 1; i >= 0; i -= 1) {
    const back = weeksBack(weekly.weeks, i);
    const option = element('option', '', `${dayText(weekly.weeks[i])} (${back} week${back === 1 ? '' : 's'} ago)`);
    option.value = weekly.weeks[i];
    picker.append(option);
  }
  picker.addEventListener('change', () => pickStart(weekly.weeks.indexOf(picker.value)));
  return picker;
}

function makeQuickPicks() {
  const group = element('div', 'change-quick');
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', 'How far back');
  QUICK_PICKS.forEach(([label, back]) => {
    const button = element('button', 'change-quick-btn', label);
    button.type = 'button';
    button.dataset.index = String(back === null ? 0 : indexBack(weekly.weeks, back));
    button.addEventListener('click', () => pickStart(Number(button.dataset.index)));
    group.append(button);
  });
  return group;
}

function legendBlock(changes) {
  const list = element('ul', 'change-legend');
  list.setAttribute('aria-label', 'Counties by change in Drought Monitor category');
  const unknown = changes.filter((x) => x.steps === null).length;
  const none = { key: 'unknown', label: NO_VALUE, color: '#FFFFFF' };
  [...CLASSES, ...(unknown ? [none] : [])].forEach((c) => {
    const row = element('li', 'change-legend-row');
    row.dataset.class = c.key;
    const n = c === none ? unknown : changes.filter((x) => classFor(x.steps) === c).length;
    row.append(swatch(c.color), element('span', 'change-legend-label', c.label), element('b', 'change-count', String(n)));
    list.append(row);
  });
  return list;
}

function countyBlock(fips) {
  const block = element('div', 'change-county');
  const then = categoryAt(fips, startIndex);
  const now = categoryAt(fips, latestIndex());
  block.append(
    element('h3', 'change-county-name', `${names[fips] || fips}: ${stepWords(stepsFor(fips)).toLowerCase()}`),
    element('p', 'change-county-line', `${dayText(weekly.weeks[startIndex])}: ${categoryWords(then)}`),
    element('p', 'change-county-line', `${dayText(weekly.weeks[latestIndex()])}: ${categoryWords(now)}`),
  );
  return block;
}

// A small table: a heading, then a line for each [label, value].
function numberBlock(title, rows) {
  const table = element('dl', 'change-numbers');
  rows.forEach(([label, value]) => {
    const row = element('div', 'change-numbers-row');
    row.append(element('dt', '', label), element('dd', '', value));
    table.append(row);
  });
  return [element('h3', 'change-list-title', title), table];
}

// Statewide: how many counties were in drought at the start week and are now.
function stateNumbers() {
  const all = Object.keys(weekly.county_worst);
  const count = (index, fits) => all.map((fips) => categoryAt(fips, index)).filter((c) => c !== null && fits(c)).length;
  const thenNow = (fits) => `${count(startIndex, fits)} then, ${count(latestIndex(), fits)} now`;
  return numberBlock(`Counties since ${dayText(weekly.weeks[startIndex])}`, [
    ['In drought (D1 or worse)', thenNow((c) => c >= DROUGHT)],
    ['In extreme or exceptional drought', thenNow((c) => c >= EXTREME)],
    ['Not even abnormally dry', thenNow((c) => c < 0)],
  ]);
}

// A county: its 12 months in numbers (its category then and now is in the story card), from the weeks with a value.
function countyNumbers(fips) {
  const known = weekly.weeks.map((week, i) => ({ week, category: categoryAt(fips, i) })).filter((w) => w.category !== null);
  if (!known.length) {
    return numberBlock(`${names[fips] || fips}, last 12 months`, [['Weekly category', NO_VALUE]]);
  }
  const values = known.map((w) => w.category);
  let last = values.length - 1;
  while (last > 0 && values[last] === values[last - 1]) {
    last -= 1;
  }
  const changed = last ? `${values[last] < values[last - 1] ? 'Better' : 'Worse'} by ${dayText(known[last].week)}` : 'No change in 12 months';
  return numberBlock(`${names[fips] || fips}, last 12 months`, [
    ['Weeks in drought (D1 or worse)', `${values.filter((c) => c >= DROUGHT).length} of ${values.length}`],
    ['Worst category', categoryWords(Math.max(...values))],
    ['Last change', changed],
  ]);
}

// The numbers, then the counties that improved most, worsened most, and are in drought in the same category as then,
// each county a button that picks it.
function drawLists(changes, picked) {
  const byName = (a, b) => a.name.localeCompare(b.name);
  const now = (x) => categoryAt(x.fips, latestIndex());
  const better = changes.filter((x) => x.steps < 0).sort((a, b) => a.steps - b.steps || byName(a, b));
  const worse = changes.filter((x) => x.steps > 0).sort((a, b) => b.steps - a.steps || byName(a, b));
  const stuck = changes.filter((x) => x.steps === 0 && now(x) >= DROUGHT).sort((a, b) => now(b) - now(a) || byName(a, b));
  const since = dayText(weekly.weeks[startIndex]);
  const blocks = [[`Improved most since ${since}`, better], [`Worsened most since ${since}`, worse],
    [`In drought, same category as then: ${countiesText(stuck.length)}`, stuck]].filter(([, list]) => list.length);
  parts.lists.replaceChildren(...(picked ? countyNumbers(picked) : stateNumbers()), ...blocks.flatMap(([title, list]) => {
    const items = list.slice(0, LIST_LENGTH).map((x) => {
      const button = element('button', 'change-rank');
      button.type = 'button';
      button.dataset.fips = x.fips;
      const then = categoryAt(x.fips, startIndex);
      const codes = x.steps ? `${shortCode(then)} to ${shortCode(now(x))}` : `still ${shortCode(then)}`;
      button.append(element('span', '', x.name), element('span', 'change-rank-codes', codes));
      button.addEventListener('click', () => ctx.state.set({ county: x.fips }));
      return button;
    });
    return [element('h3', 'change-list-title', title), ...items];
  }));
}

// Redrawing the card takes its controls out of the page for a moment, and a control taken out loses keyboard focus
// (it falls to <body>). So the focused control is noted before and focused again after: the same week picker or
// quick-pick button, or the new rank button of the same county.
function focusedInCard() {
  const active = document.activeElement;
  return active && (parts.card.contains(active) || parts.lists.contains(active)) ? active : null;
}

function refocus(was) {
  if (!was || document.activeElement === was) {
    return;
  }
  const target = was.isConnected ? was : was.dataset.fips && parts.lists.querySelector(`.change-rank[data-fips="${was.dataset.fips}"]`);
  if (target) {
    target.focus();
  }
}

function drawCard() {
  const focused = focusedInCard();
  const changes = allChanges();
  const improved = changes.filter((x) => x.steps < 0).length;
  const worse = changes.filter((x) => x.steps > 0).length;
  const latest = dayText(weekly.weeks[latestIndex()]);
  const headline = element('h2', 'change-headline', summaryText(improved, worse, periodText()));
  const sub = element('p', 'change-sub',
    `Change in each county's Drought Monitor category from ${dayText(weekly.weeks[startIndex])} to ${latest}.`);
  parts.picker.value = weekly.weeks[startIndex];
  [...parts.quick.children].forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.index) === startIndex)));
  const since = element('label', 'change-since');
  since.append(element('span', '', 'Since'), parts.picker);
  const picked = !ctx.state.statewide && weekly.county_worst[ctx.state.county] ? ctx.state.county : null;
  const county = picked ? [countyBlock(picked)] : [];
  const note = element('p', 'change-note',
    'A county counts at the worst category covering 10% or more of it. A step is one category: no drought, then D0 to D4.');
  drawLists(changes, picked);
  const lists = parts.listsInCard ? [parts.lists] : [];
  parts.card.replaceChildren(headline, sub, since, parts.quick, ...county, legendBlock(changes), ...lists, note);
  drawMapLegend();
  refocus(focused);
}

// ------------------------------------------------------------------ the map
function colorExpression() {
  const pairs = allChanges().filter((x) => x.steps !== null).flatMap((x) => [x.fips, classFor(x.steps).color]);
  if (!pairs.length) {
    return 'rgba(0,0,0,0)';
  }
  return ['match', ['get', 'fips'], ...pairs, 'rgba(0,0,0,0)'];
}

function drawMap() {
  const map = ctx.map;
  if (!map.getLayer(LAYER)) {
    // Over the view shapes and the playback, under the rivers, roads, county lines and labels.
    map.addLayer({ id: LAYER, type: 'fill', source: 'counties', paint: { 'fill-color': colorExpression(), 'fill-opacity': 0.9 } },
      map.getLayer('rivers') ? 'rivers' : undefined);
  } else {
    map.setPaintProperty(LAYER, 'fill-color', colorExpression());
    map.setLayoutProperty(LAYER, 'visibility', 'visible');
  }
  hideDmLayer();
}

// The Drought Monitor shapes reach into the neighboring states; hidden, so only the change colors show. Also run when
// the map settles, because on a shared link the page may add or show those shapes after the mode has started.
function hideDmLayer() {
  const map = ctx.map;
  if (on && map.getLayer(DM_LAYER) && map.getLayoutProperty(DM_LAYER, 'visibility') !== 'none') {
    map.setLayoutProperty(DM_LAYER, 'visibility', 'none');
    hiddenDmLayer = true;
  }
}

function clearMap() {
  const map = ctx.map;
  if (map.getLayer(LAYER)) {
    map.setLayoutProperty(LAYER, 'visibility', 'none');
  }
  // Shown again only while the Drought Monitor view is still on screen (otherwise the page hides it itself).
  if (hiddenDmLayer && map.getLayer(DM_LAYER) && ctx.state.view === VIEW) {
    map.setLayoutProperty(DM_LAYER, 'visibility', 'visible');
  }
  hiddenDmLayer = false;
}

function hoverText({ kind, properties }) {
  if (kind !== 'county' || !properties || !weekly.county_worst[properties.fips]) {
    return null;
  }
  const fips = properties.fips;
  const then = categoryAt(fips, startIndex);
  const now = categoryAt(fips, latestIndex());
  return { title: properties.county_name || names[fips], line: `${stepWords(stepsFor(fips))}: ${shortCode(then)} then, ${shortCode(now)} now` };
}

// ------------------------------------------------------------------ on and off
function draw() {
  drawMap();
  drawCard();
  showButton();
  setDockMode('change');   // the dock's chart is this mode's own (js/dock/change.js), from the picked start week
}

function turnOn(date) {
  if (ctx.state.topic !== TOPIC || ctx.state.view !== VIEW) {
    ctx.state.set({ topic: TOPIC, view: VIEW });
  }
  ctx.exclusive.claim(turnOff);   // ends the playback or Compare
  on = true;
  startIndex = startIndexOf(weekly.weeks, date);
  ctx.state.setParam(START_PARAM, weekly.weeks[startIndex]);
  ctx.setHoverText(hoverText);
  document.documentElement.classList.add('change-on');
  parts.card.hidden = false;
  parts.lists.hidden = false;
  const story = document.getElementById('story-card');
  if (story) {
    story.classList.add('change-on');
  }
  draw();
}

function turnOff() {
  if (!on) {
    return;
  }
  on = false;
  clearMap();
  setDockMode(null);
  ctx.setHoverText(null);
  ctx.exclusive.release();
  if (ctx.state.param(START_PARAM) !== null) {
    ctx.state.setParam(START_PARAM, null);
  }
  document.documentElement.classList.remove('change-on');
  removeMapLegend();
  parts.card.hidden = true;
  parts.lists.hidden = true;
  const story = document.getElementById('story-card');
  if (story) {
    story.classList.remove('change-on');
  }
  showButton();
}

function pickStart(index) {
  if (index < 0 || index >= latestIndex()) {
    return;
  }
  startIndex = index;
  ctx.state.setParam(START_PARAM, weekly.weeks[startIndex]);
  draw();
}

// A link with change= opens the mode; Back, Forward and a pasted link follow the address.
function followAddress() {
  const wanted = ctx.state.param(START_PARAM);
  if (!wanted || ctx.state.view !== VIEW) {
    turnOff();
    if (wanted) {
      ctx.state.setParam(START_PARAM, null);
    }
  } else if (!on || wanted !== weekly.weeks[startIndex]) {
    turnOn(wanted);
  }
  showButton();
}

// ------------------------------------------------------------------ page hooks
export async function setup(theCtx) {
  ctx = theCtx;
  const file = await ctx.data.optional('dm_weekly.json');
  weekly = file && file.weeks && file.county_worst ? knownWeeks(file) : null;
  if (!ctx.map || !weekly || weekly.weeks.length < 2) {
    weekly = null;
    if (ctx.state.param(START_PARAM) !== null) {
      ctx.state.setParam(START_PARAM, null);
    }
    return;
  }
  const counties = await ctx.data.optional('counties.geojson');
  ((counties && counties.features) || []).forEach((f) => { names[f.properties.fips] = f.properties.county_name; });
  addStyleSheet();
  parts = { button: makeButton(), card: makeCard() };
  parts.picker = makePicker();
  parts.quick = makeQuickPicks();
  showButton();   // first, so the card can go under the button when the page has no story card
  mountCard();
  watchOtherViewButtons();
  ctx.map.on('idle', hideDmLayer);
  window.addEventListener(PICK_EVENT, (event) => on && pickStart(weekly.weeks.indexOf(event.detail.week)));
  // state.js reads the address first (it listened first), so ctx.state.param already has the new week.
  window.addEventListener('hashchange', followAddress);
  window.addEventListener('popstate', followAddress);
  ctx.state.subscribe((state, changed) => {
    if (changed.view && state.view !== VIEW) {
      turnOff();
    }
    if (on && changed.county) {
      drawCard();
    }
    showButton();
  });
  followAddress();
  if (on) {
    fitLinkedMode();   // on a phone this mode's card is taller and would lie over the north of the state
  }
}
