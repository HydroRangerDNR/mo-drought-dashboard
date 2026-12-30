// Plan indices: while the "Plan indices" map view is shown, the county tooltip says which phase of the 2023 Missouri
// Drought Mitigation and Response Plan the county's primary indices point to ("Indices point to Phase 2 (Alert) · 3 of
// 4 primary indices") in place of its Drought Monitor category, so the words match the colors on the map. The lines
// come from views/plan.json, written each morning by pipeline/features/f_scorecard.py; the page draws the view itself.
//
// The view also gets a "How does this work?" button under the headline. It opens a window that walks through one
// county's color in three steps with that county's own numbers. Every index's phase is read from the county's
// scorecard (panels.json, written by the same pipeline step), so this file never applies a trigger value itself; it
// only lines the phases up and takes the middle one, the pipeline's rule, to show how the map's color comes out.

let hoverLines = {};
let planView = null;         // views/plan.json: { classes, fips, hover }
let context = null;
let button = null;
let fallbackWrap = null;     // used only while the page has no #story-actions slot
let dialog = null;
let picker = null;
let body = null;
let panels = null;
let places = null;

const VIEW = 'plan';
const EXAMPLE = '29091';     // Howell County, shown when no county is picked (the first county with data if not)
const SLOT = 104;            // px, width of one place in the line of phases; also how far a mark slides

// Table E1 of the 2023 plan, one entry per primary index, as printed (labels only: the phase of each index comes from
// the scorecard). `match` finds the index's row in the scorecard by the start of its name. The printed table leaves
// the minus sign off the Phase 4 values of the three signed indices; they are shown as negative, as the pipeline
// reads them.
const TABLE_E1 = [
  { match: 'U.S. Drought Monitor', name: 'U.S. Drought Monitor', short: 'Drought Monitor',
    triggers: ['None', 'D0', 'D1', 'D2', 'D3 or D4'] },
  { match: 'Precipitation index', name: 'Precipitation index, 3 months', short: 'Precipitation',
    triggers: ['Above -0.50', '-0.50 to -0.99', '-1.00 to -1.49', '-1.50 to -1.99', '-2.00 or lower'] },
  { match: 'Palmer index', name: 'Palmer index', short: 'Palmer',
    triggers: ['Above -0.50', '-0.50 to -1.49', '-1.50 to -2.99', '-3.00 to -3.99', '-4.00 or lower'] },
  { match: 'Crop Moisture Index', name: 'Crop Moisture Index', short: 'Crop Moisture',
    triggers: ['Above 0.00', '0.00 to -0.99', '-1.00 to -1.99', '-2.00 to -2.99', '-3.00 or lower'] },
  { match: 'Streamflow', name: 'Streamflow percentile, 28 days', short: 'Streamflow',
    triggers: ['Above 25', '10 to 25', '6 to 9', '2 to 5', 'Below 2'] },
];

export async function setup(ctx) {
  context = ctx;
  // The same file the page loads to color the counties (loaded once per visit, shared).
  planView = await ctx.data.optional('views/plan.json');
  hoverLines = (planView && planView.hover) || {};
  addStyleSheet();
  button = makeButton();
  ctx.state.subscribe(placeButton);
  window.addEventListener('hashchange', placeButton);
  placeButton();
}

// The tooltip for a county while the view is shown; anything else keeps its usual tooltip.
function countyTooltip({ kind, properties }) {
  if (kind !== 'county' || !properties || !hoverLines[properties.fips]) {
    return null;
  }
  return { title: properties.county_name, line: hoverLines[properties.fips] };
}

export function onView(viewKey, ctx) {
  ctx.setHoverText(ctx.active ? countyTooltip : null);
  placeButton();
}

// ---------------------------------------------------------------- the button

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') {
      node.className = value;
    } else if (key.startsWith('on')) {
      node.addEventListener(key.slice(2), value);
    } else if (value !== null && value !== undefined && value !== false) {
      node.setAttribute(key, value);
    }
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./plan.css', import.meta.url).href;
  document.head.append(link);
}

function makeButton() {
  return el('button', { type: 'button', class: 'plan-how', 'aria-haspopup': 'dialog', onclick: openDialog },
    'How does this work?');
}

// Puts the button in the left card's row of small buttons, shown only on this view. The left card may be redrawn on
// any change of state, so the slot is looked up every time. Until the page has the slot, the button floats in a
// corner of the page so it can still be used and tested.
function placeButton() {
  if (!button) {
    return;
  }
  const slot = document.getElementById('story-actions');
  if (slot) {
    if (button.parentElement !== slot) {
      slot.append(button);
    }
    if (fallbackWrap) {
      fallbackWrap.remove();
      fallbackWrap = null;
    }
  } else if (!fallbackWrap) {
    fallbackWrap = el('div', { class: 'plan-how-wrap' }, button);
    document.body.append(fallbackWrap);
  }
  const shown = context.state.view === VIEW;
  button.hidden = !shown;
  if (fallbackWrap) {
    fallbackWrap.hidden = !shown;
  }
}

// ---------------------------------------------------------------- the county's numbers, from its scorecard

function phaseName(phase) {
  return planView.classes[phase][1];          // "Phase 4 Emergency"
}

function phaseColor(phase) {
  return planView.classes[phase][0];
}

// The rows of the county's "Primary indices" table: { name, when, words, phase } each, phase null when the index has no
// value. The scorecard HTML is written and escaped by the pipeline; it is parsed here, never put on the page.
function scorecardRows(fips) {
  const html = (((panels || {})[fips] || {})[VIEW] || {}).nums_html || '';
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const heading = [...doc.querySelectorAll('div')].find((d) => d.textContent.trim().startsWith('Primary indices'));
  const table = heading && heading.nextElementSibling;
  if (!table || table.tagName !== 'TABLE') {
    return [];
  }
  return [...table.rows].map((row) => {
    const [first, ...cells] = row.cells;
    const whenDiv = first.querySelector('div');
    const when = whenDiv ? whenDiv.textContent.trim() : '';
    const name = whenDiv ? first.firstChild.textContent.trim() : first.textContent.trim();
    const phaseCell = cells.find((c) => /^Phase \d/.test(c.textContent.trim()));
    return {
      name,
      when,
      words: cells[0] ? cells[0].textContent.trim() : '',
      phase: phaseCell ? Number(phaseCell.textContent.trim().match(/^Phase (\d)/)[1]) : null,
    };
  });
}

// The scorecard rows matched to the rows of Table E1, in the table's order.
function indexRows(fips) {
  const rows = scorecardRows(fips);
  return TABLE_E1.map((entry, order) => {
    const row = rows.find((r) => r.name.startsWith(entry.match)) || { when: '', words: 'Not available', phase: null };
    return { ...entry, ...row, name: entry.name, order, when: shortWhen(row.when) };
  });
}

// "3 months, Sep-Nov, climate division 5" -> "Sep-Nov": the table already says which index it is.
function shortWhen(when) {
  return (when || '').replace(/^3 months, /, '').replace(/, climate division \d+$/, '');
}

// The middle phase of the indices that have one, with an even count the lower of the two middle ones: the same rule
// as middle_phase() in pipeline/features/f_scorecard.py. Ties keep the table's order, so the line reads steadily.
function lineUpPhases(rows) {
  const lined = rows.filter((r) => r.phase !== null).sort((a, b) => a.phase - b.phase || a.order - b.order);
  if (!lined.length) {
    return { rows, lined, middle: -1, even: false, phase: null };
  }
  const middle = Math.floor((lined.length - 1) / 2);
  return { rows, lined, middle, even: lined.length % 2 === 0, phase: lined[middle].phase };
}

// "-1.51, drier than normal" -> "-1.51"; "17th percentile, below normal" -> "17th percentile".
function shortValue(row) {
  return row.phase === null ? 'No value' : row.words.split(',')[0];
}

function whyMissing(row) {
  if (/discontinued/i.test(row.words)) {
    return 'NOAA stopped publishing it';
  }
  if (row.words === 'No streamgage') {
    return 'no streamgage in the county';
  }
  if (/10 years/.test(row.words)) {
    return 'too little streamgage record';
  }
  return 'no value now';
}

function countyName(fips) {
  return (places[fips] && places[fips].county_name) || `County ${fips}`;
}

function countiesByName() {
  return Object.keys(planView.fips).sort((a, b) => countyName(a).localeCompare(countyName(b)));
}

// Statewide, the window shows Howell County, or the first county by name whose indices have a phase.
function exampleCounty() {
  if (planView.fips[EXAMPLE] !== null && planView.fips[EXAMPLE] !== undefined) {
    return EXAMPLE;
  }
  return countiesByName().find((f) => planView.fips[f] !== null && planView.fips[f] !== undefined)
    || countiesByName()[0];
}

// ---------------------------------------------------------------- the window

function swatch(color) {
  return el('i', { class: 'plan-swatch', style: `background:${color}`, 'aria-hidden': 'true' });
}

function lookupTable({ rows }) {
  const head = el('tr', {}, el('th', { scope: 'col' }, 'Index'), el('th', { scope: 'col' }, 'Value now'),
    planView.classes.map((c, i) => el('th', { scope: 'col' },
      el('i', { class: 'strip', style: `background:${phaseColor(i)}`, 'aria-hidden': 'true' }),
      `Phase ${i}`, el('span', {}, c[1].replace(/^Phase \d /, '')))));
  const lines = rows.map((row) => el('tr', { class: row.phase === null ? 'skipped' : '' },
    el('th', { scope: 'row' }, row.name, row.phase === null ? el('span', {}, `Skipped: ${whyMissing(row)}`) : null),
    el('td', { class: 'value' }, shortValue(row), row.phase === null || !row.when ? null : el('span', {}, row.when)),
    row.triggers.map((range, i) => (i === row.phase
      ? el('td', { class: 'match' }, swatch(phaseColor(i)), range, el('span', { class: 'plan-unseen' }, ' (matches)'))
      : el('td', {}, range)))));
  return el('div', { class: 'plan-scroll' },
    el('table', {}, el('caption', { class: 'plan-unseen' }, 'Trigger values of Table E1 for each primary index'),
      el('thead', {}, head), el('tbody', {}, lines)));
}

function lineUp({ lined, middle, even }) {
  const byOrder = [...lined].sort((a, b) => a.order - b.order);
  const marks = lined.map((row, i) => el('li', { class: i === middle ? 'chosen' : '', 'data-from': byOrder.indexOf(row) },
    el('b', { class: row.phase > 2 ? 'dark' : '', style: `background:${phaseColor(row.phase)}` },
      el('span', { class: 'plan-unseen' }, 'Phase '), String(row.phase)),
    el('span', {}, row.short)));
  const tie = even && lined[middle].phase === lined[middle + 1].phase;
  const label = !even ? 'Middle' : tie ? 'Middle two, the same' : 'Middle two, lower one is used';
  return el('div', { class: 'line', style: `--slot:${SLOT}px` }, el('ol', {}, marks),
    el('div', { class: 'bracket', style: `margin-left:${middle * SLOT}px;width:${(even ? 2 : 1) * SLOT}px` }, label));
}

function answer(found, fips) {
  if (found.phase === null) {
    return el('div', { class: 'answer', 'data-phase': '' },
      el('strong', {}, 'No primary index has a value'), el('div', {}, `${countyName(fips)} is not colored on the map`));
  }
  const list = found.lined.map((r) => r.phase).join(', ');
  return el('div', { class: 'answer', 'data-phase': String(found.phase) },
    el('div', {}, `${found.even ? 'Lower middle' : 'Middle'} of ${list}`),
    el('strong', {}, swatch(phaseColor(found.phase)), `Points to ${phaseName(found.phase)}`),
    el('div', {}, `The color of ${countyName(fips)} on the map`));
}

function choices() {
  return el('details', {}, el('summary', {}, 'What comes from the plan, and what this dashboard chose'),
    el('div', {},
      el('div', {}, el('h4', {}, 'From the 2023 state drought plan'), el('ul', {},
        el('li', {}, 'The five primary indices and the values that point to each phase (Table E1).'),
        el('li', {}, 'That the indices are used together, as a "convergence of evidence". The plan gives no formula.'),
        el('li', {}, 'That officials may act on any single index.'),
        el('li', {}, 'The printed table shows the Phase 4 values for precipitation, Palmer and Crop Moisture without '
          + 'minus signs. This dashboard reads them as negative.'))),
      el('div', {}, el('h4', {}, 'Chosen for this dashboard'), el('ul', {},
        el('li', {}, 'The middle phase, and the lower one when two are in the middle.'),
        el('li', {}, 'Which indices count: the five primary ones. Evaporative demand (EDDI) and QuickDRI, the plan\'s '
          + 'secondary indices for fast change, are shown in the scorecard but not counted.'),
        el('li', {}, 'An index with no value is skipped.'),
        el('li', {}, 'Drought Monitor: the worst category that, with anything worse, covers 10% or more of the county.'),
        el('li', {}, 'Precipitation: the 3-month index for the county\'s climate division.'),
        el('li', {}, 'Streamflow: the middle value of the county\'s streamgages, rounded to a whole number.')))));
}

function step(n, title, note, ...parts) {
  return el('section', {}, el('h3', {}, `${n}. ${title}`), el('p', {}, note), ...parts);
}

function makeDialog() {
  picker = el('select', { id: 'plan-explain-county', onchange: () => show(picker.value) },
    countiesByName().map((f) => el('option', { value: f }, countyName(f))));
  body = el('div', { class: 'plan-explain-body' });
  const close = el('button', { type: 'button', class: 'close', onclick: () => dialog.close() }, 'Close');
  dialog = el('dialog', { class: 'plan-explain', 'aria-labelledby': 'plan-explain-title' },
    el('header', {}, el('h2', { id: 'plan-explain-title' }, 'How the map picks a county\'s color'),
      el('label', { for: 'plan-explain-county' }, 'County'), picker, close),
    body);
  dialog.addEventListener('keydown', trapFocus);
  // A press on the dimmed page around the window closes it.
  dialog.addEventListener('mousedown', (event) => {
    if (event.target === dialog) {
      event.preventDefault();
      dialog.close();
    }
  });
  // The left card may have been redrawn while the window was open; focus returns to the button that is there now.
  dialog.addEventListener('close', () => {
    if (button && button.isConnected && !button.hidden) {
      button.focus();
    }
  });
  document.body.append(dialog);
}

// Tab and Shift+Tab cycle through the window's controls (the county list, Close, the "What comes from the plan" line
// and anything focusable in the steps) and never leave it while it is open. Esc closes it (the browser's own <dialog>
// behavior; the page's Esc shortcut leaves an open window alone).
function trapFocus(event) {
  if (event.key !== 'Tab') {
    return;
  }
  const stops = [...dialog.querySelectorAll('select, button, summary, a[href], [tabindex="0"]')]
    .filter((node) => node.offsetParent !== null);
  if (!stops.length) {
    return;
  }
  const first = stops[0];
  const last = stops[stops.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
}

// The marks start in the table's order and slide into line, so "put them in order" can be seen.
function slide() {
  if (context.reducedMotion || !Element.prototype.animate) {
    return;
  }
  body.querySelectorAll('.line li').forEach((mark, i) => {
    const from = (Number(mark.dataset.from) - i) * SLOT;
    if (from) {
      mark.animate([{ transform: `translateX(${from}px)` }, { transform: 'none' }],
        { duration: 650, delay: 350, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards' });
    }
  });
}

function show(fips) {
  const found = lineUpPhases(indexRows(fips));
  const wasOpen = Boolean(body.querySelector('details[open]'));
  const more = choices();
  more.open = wasOpen;
  picker.value = fips;
  const note = context.state.statewide && fips === exampleCounty()
    ? el('p', { class: 'example' }, `${countyName(fips)} is shown as an example. Pick any county above.`) : null;
  body.replaceChildren(...[note,
    step(1, 'Match each index to a phase',
      'The 2023 state drought plan lists the values of each index that point to each phase (its Table E1). '
      + 'The outlined box holds this county\'s latest value.', lookupTable(found)),
    step(2, 'Put the phases in order and take the middle one',
      'The plan gives no formula for combining the indices. Taking the middle phase is this dashboard\'s choice, so '
      + 'one extreme index does not set the color by itself. An index with no value is skipped.',
      el('div', { class: 'result', 'aria-live': 'polite' }, found.lined.length ? lineUp(found) : null,
        answer(found, fips))),
    step(3, 'Treat it as a signal, not a declaration',
      'State officials declare drought phases; this map does not. The plan also lets officials act on any single '
      + 'index.'),
    more].filter(Boolean));
  slide();
}

async function openDialog() {
  [panels, places] = await Promise.all([context.data.optional('panels.json'), context.data.optional('places.json')]);
  panels = panels || {};
  places = places || {};
  if (!planView) {
    return;
  }
  if (!dialog) {
    makeDialog();
  }
  dialog.showModal();
  const county = context.state.statewide ? exampleCounty() : context.state.county;
  show(planView.fips[county] !== undefined ? county : exampleCounty());
  body.scrollTop = 0;
}
