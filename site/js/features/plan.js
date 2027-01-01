// Plan indices: the "How does this work?" button under the headline of the "Plan indices" map view, and the window it
// opens. The window first says what is this dashboard's judgment (taking the middle phase of a county's indices), why,
// and what that choice changes; then it walks through one county's color in three steps with that county's own numbers.
//
// Every value, phase, trigger text and count comes from dock/plan.json (pipeline/features/g_plan.py), the file of the
// view's chart, so this file never applies a trigger value itself; it only lines the phases up and takes the middle
// one, the pipeline's rule, to show how the map's color comes out. What the plan says is quoted from its Appendix E.

let planView = null;         // views/plan.json: { classes, fips }
let planData = null;         // dock/plan.json: { indices, counties, statewide }
let context = null;
let button = null;
let fallbackWrap = null;     // used only while the page has no #story-actions slot
let dialog = null;
let picker = null;
let body = null;
let status = null;           // for screen readers: the phase of the county picked in the window
let places = null;

const VIEW = 'plan';
const EXAMPLE = '29091';     // Howell County, shown when no county is picked (the first county with data if not)
const PLAN_PAGE = 'https://dnr.mo.gov/sites/dnr/files/vfc/2023/05/main/mo-drought-mitigation-plan-2023.pdf#page=303'; // page E-1

export async function setup(ctx) {
  context = ctx;
  // The files the page loads to color the counties and to draw the view's chart (loaded once per visit, shared).
  [planView, planData] = await Promise.all([ctx.data.optional('views/plan.json'), ctx.data.optional('dock/plan.json')]);
  addStyleSheet();
  button = makeButton();
  ctx.state.subscribe(placeButton);
  window.addEventListener('hashchange', placeButton);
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

// The county's primary indices in the plan's order: { name, short, triggers, order } with { phase, value, when }, or
// with phase null and { why } when the index has no value.
function indexRows(fips) {
  return planData.indices.map((index, order) => ({ ...index, order, ...planData.counties[fips][order] }));
}

// The middle phase of the indices that have one, with an even count the lower of the two middle ones: the same rule
// as middle_phase() in pipeline/features/f_scorecard.py. Ties keep the table's order, so the line reads steadily.
// split: the two in the middle have different phases, so taking the lower one matters.
function lineUpPhases(rows) {
  const lined = rows.filter((r) => r.phase !== null).sort((a, b) => a.phase - b.phase || a.order - b.order);
  if (!lined.length) {
    return { rows, lined, middle: -1, even: false, split: false, phase: null };
  }
  const middle = Math.floor((lined.length - 1) / 2);
  const even = lined.length % 2 === 0;
  const { phase } = lined[middle];
  return { rows, lined, middle, even, split: even && lined[middle + 1].phase !== phase, phase };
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

// ---------------------------------------------------------------- the judgment, at the top of the window

// What the choice changes: the counties in each phase, and this county's phase, had the highest index, the middle one
// or the lowest decided. Under them the Drought Monitor alone, because the plan's text describes each of Phases 1 to 4 by
// a Drought Monitor category: a reader of the plan will look for it.
function rulesTable({ lined, phase }, fips) {
  const { rules, indices } = planData.statewide;
  const monitor = planData.indices.findIndex((index) => index.key === 'usdm');
  const row = (name, counts, own, attrs = {}) => el('tr', attrs, el('th', { scope: 'row' }, name),
    counts.map((n) => el('td', {}, String(n))),
    el('td', { class: 'own' }, own === null ? 'No value' : [swatch(phaseColor(own)), `Phase ${own}`]));
  const table = el('table', { class: 'rules' }, el('caption', {}, 'What the choice changes today: counties in each phase'),
    el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Index that decides'),
      planView.classes.map((c, i) => el('th', { scope: 'col', 'aria-label': `Phase ${i}` },
        el('i', { class: 'strip', style: `background:${phaseColor(i)}`, 'aria-hidden': 'true' }), el('span', {}, 'Phase '), `${i}`)),
      el('th', { scope: 'col' }, countyName(fips)))),
    el('tbody', {},
      row('Highest', rules.highest, lined.length ? lined[lined.length - 1].phase : null),
      row('Middle (this map)', rules.middle, phase, { class: 'ours' }),
      row('Lowest', rules.lowest, lined.length ? lined[0].phase : null)));
  if (!indices[monitor].counts.some(Boolean)) {
    return table;                             // no Drought Monitor today
  }
  table.append(el('tfoot', {}, row('Drought Monitor alone', indices[monitor].counts, planData.counties[fips][monitor].phase)));
  return el('div', {}, table, el('p', { class: 'rules-note' }, 'The plan\'s text also describes Phases 1 to 4 by their Drought '
    + 'Monitor category (pages E-3 and E-4). On this map the Drought Monitor counts no more than any other index.'));
}

// What a missing streamflow value can do to a county's phase, with today's numbers; '' when it would raise none.
function missingFlow(all) {
  const { indices, rules, without_flow: without } = planData.statewide;
  const { missing } = indices[planData.indices.findIndex((index) => index.key === 'flow')];
  if (!missing || !without.raised) {
    return '';
  }
  const top = planView.classes.length - 1;
  return `The ${missing} counties with no streamflow value are judged on fewer indices, which can raise their phase: without `
    + `streamflow, ${without.raised} of the other ${all - missing} counties would come out higher today`
    + `${without.counts[top] > rules.middle[top] ? `, and Phase ${top} would have ${without.counts[top]} counties, not ${rules.middle[top]}` : ''}. `;
}

function judgment(found, fips) {
  const { apart, lower_of_two: lowerOfTwo } = planData.statewide;
  const all = Object.keys(planData.counties).length;
  const reason = (lead, ...rest) => el('li', {}, el('strong', {}, lead), ' ', ...rest);
  return el('section', { class: 'judgment' },
    el('h3', {}, 'The phase on this map is this dashboard\'s judgment, not a State declaration'),
    el('p', {}, el('strong', {}, 'The plan\'s part: '), 'the 2023 state drought plan proposes the values of each index that '
      + 'point to each phase. Phase 0 (Advisory) "represents the lack of drought conditions." Officials may declare a phase '
      + 'on any one index, but the plan says the five are generally meant to be used together. It gives no formula for that.'),
    el('p', {}, el('strong', {}, 'This dashboard\'s part: '), 'it takes the middle phase of a county\'s indices.'),
    el('div', { class: 'why' },
      el('div', {}, el('h4', {}, 'Why the middle'), el('ul', {},
        reason('It uses the indices together.', 'The plan says they are "generally intended to be used in concert with '
          + 'each other" (', el('a', { href: PLAN_PAGE, target: '_blank', rel: 'noopener' }, 'Appendix E, page E-1'), ').'),
        reason('No single index decides.', 'The plan allows a declaration on one index, but says of Phase 1 that a signal '
          + 'by one alone "does not mandate a declaration." The map shows a phase only when more than half of the county\'s '
          + 'indices point to it or to a higher one.'),
        reason('The indices often disagree.', 'They measure different things over different spans of time. Today they are '
          + `two or more phases apart in ${apart} of ${all} counties.`),
        reason('When two are in the middle, the lower one is used,', 'because only half of the indices reach the higher '
          + `one. Using the higher one would raise ${lowerOfTwo} ${lowerOfTwo === 1 ? 'county' : 'counties'} today.`))),
      rulesTable(found, fips)),
    el('p', {}, el('strong', {}, 'What it can miss: '), `an index far above the others is outvoted. ${missingFlow(all)}`
      + 'The chart under the map shows where every index points, so you can weigh them yourself.'));
}

// ---------------------------------------------------------------- the window

function swatch(color) {
  return el('i', { class: 'plan-swatch', style: `background:${color}`, 'aria-hidden': 'true' });
}

// Each index's value and the trigger values of every phase, the matching one outlined. A phone has no room for five
// phases side by side: there only the outlined one shows, with its phase in words (.plan-narrow in plan.css).
function lookupTable({ rows }) {
  const head = el('tr', {}, el('th', { scope: 'col' }, 'Index'), el('th', { scope: 'col' }, 'Value now'),
    planView.classes.map((c, i) => el('th', { scope: 'col' },
      el('i', { class: 'strip', style: `background:${phaseColor(i)}`, 'aria-hidden': 'true' }),
      `Phase ${i}`, el('span', {}, c[1].replace(/^Phase \d /, '')))),
    el('th', { scope: 'col', class: 'plan-narrow' }, 'Points to'));
  const lines = rows.map((row) => el('tr', { class: row.phase === null ? 'skipped' : '' },
    el('th', { scope: 'row' }, row.name, el('span', {}, row.phase === null ? `Skipped: ${row.why}` : row.measures)),
    el('td', { class: 'value' }, row.phase === null ? 'No value' : row.value, row.when ? el('span', {}, row.when) : null),
    row.triggers.map((range, i) => (i === row.phase
      ? el('td', { class: 'match' }, swatch(phaseColor(i)), el('b', { class: 'plan-narrow' }, `Phase ${i}`),
        el('span', { class: 'range' }, range), el('span', { class: 'plan-unseen' }, ' (matches)'))
      : el('td', {}, range)))));
  return el('table', { class: 'lookup' },
    el('caption', { class: 'plan-unseen' }, 'Trigger values of Table E1 for each primary index'),
    el('thead', {}, head), el('tbody', {}, lines));
}

function lineUp({ lined, middle, even, split }) {
  const byOrder = [...lined].sort((a, b) => a.order - b.order);
  const marks = lined.map((row, i) => el('li', { class: i === middle ? 'chosen' : '', 'data-from': byOrder.indexOf(row) },
    el('b', { class: row.phase > 2 ? 'dark' : '', style: `background:${phaseColor(row.phase)}` },
      el('span', { class: 'plan-unseen' }, 'Phase '), String(row.phase)),
    el('span', {}, row.short)));
  const label = !even ? 'Middle' : split ? 'Middle two, lower one is used' : 'Middle two, the same';
  return el('div', { class: 'line', style: `--marks:${lined.length};--first:${middle};--wide:${even ? 2 : 1}` },
    el('ol', {}, marks), el('div', { class: 'bracket' }, label));
}

function answer(found, fips) {
  if (found.phase === null) {
    return el('div', { class: 'answer', 'data-phase': '' },
      el('strong', {}, 'No primary index has a value'), el('div', {}, `${countyName(fips)} is not colored on the map`));
  }
  const list = found.lined.map((r) => r.phase).join(', ');
  return el('div', { class: 'answer', 'data-phase': String(found.phase) },
    el('div', {}, `${found.split ? 'Lower middle' : 'Middle'} of ${list}`),
    el('strong', {}, swatch(phaseColor(found.phase)), `Points to ${phaseName(found.phase)}`),
    el('div', {}, `The color of ${countyName(fips)} on the map`));
}

function choices() {
  return el('details', {}, el('summary', {}, 'What comes from the plan, and what this dashboard chose'),
    el('div', {},
      el('div', {}, el('h4', {}, 'From the 2023 state drought plan'), el('ul', {},
        el('li', {}, 'The five primary indices and the values that point to each phase (Table E1).'),
        el('li', {}, 'That the indices are used together, as a "convergence of evidence". The plan gives no formula.'),
        el('li', {}, 'That a phase may be declared on any one index.'),
        el('li', {}, 'The printed table shows the Phase 4 values for precipitation, Palmer and Crop Moisture without '
          + 'minus signs. This dashboard reads them as negative.'))),
      el('div', {}, el('h4', {}, 'Chosen for this dashboard'), el('ul', {},
        el('li', {}, 'The middle phase, and the lower one when two are in the middle.'),
        el('li', {}, 'Which indices count: the five primary ones, each the same, although the Drought Monitor already '
          + 'draws on several kinds of data. The plan\'s secondary indices for fast change are not counted: evaporative '
          + 'demand (EDDI) is shown in the card, and QuickDRI is published only as a map.'),
        el('li', {}, 'An index with no value is skipped.'),
        el('li', {}, 'Drought Monitor: the worst category that, with anything worse, covers 10% or more of the county.'),
        el('li', {}, 'Precipitation: the 3-month index for the county\'s climate division, a group of counties.'),
        el('li', {}, 'Streamflow: the middle value of the county\'s streamgages, rounded to a whole number.')))));
}

function step(n, title, note, ...parts) {
  return el('section', {}, el('h3', {}, `${n}. ${title}`), el('p', {}, note), ...parts);
}

function makeDialog() {
  picker = el('select', { id: 'plan-explain-county', onchange: () => show(picker.value) },
    countiesByName().map((f) => el('option', { value: f }, countyName(f))));
  body = el('div', { class: 'plan-explain-body' });
  status = el('p', { class: 'plan-unseen', role: 'status' });   // stays while the body is drawn anew, so it is read aloud
  const close = el('button', { type: 'button', class: 'close', onclick: () => dialog.close() }, 'Close');
  dialog = el('dialog', { class: 'plan-explain', 'aria-labelledby': 'plan-explain-title' },
    el('header', {}, el('h2', { id: 'plan-explain-title' }, 'How the map picks a county\'s color'),
      el('label', { for: 'plan-explain-county' }, 'County'), picker, close),
    body, status);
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
    const from = (Number(mark.dataset.from) - i) * mark.offsetWidth;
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
    judgment(found, fips),
    step(1, 'Match each index to a phase',
      'Table E1 of the plan lists the values that point to each phase. The outlined box is the one that holds this '
      + 'county\'s latest value. For precipitation, Palmer and Crop Moisture, below 0 is drier than normal.', lookupTable(found)),
    step(2, 'Put the phases in order and take the middle one',
      'The middle is this dashboard\'s choice. An index with no value is skipped.',
      el('div', { class: 'result' }, found.lined.length ? lineUp(found) : null,
        answer(found, fips))),
    step(3, 'Treat it as a signal, not a declaration',
      'State officials declare drought phases; this map does not. The plan lets them act on any single index, and also '
      + 'weigh forecasts and what farmers, water suppliers and others see. This map does not count those.'),
    more].filter(Boolean));
  status.textContent = `${countyName(fips)}: ${found.phase === null ? 'no primary index has a value' : `points to ${phaseName(found.phase)}`}`;
  slide();
}

async function openDialog() {
  places = (await context.data.optional('places.json')) || {};
  if (!planView || !planData) {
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
