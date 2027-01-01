// Drought Monitor, right card (from the approved mock-up 1A v4):
//   1. "Most severe now, past 12 months": on the Drought Monitor view for the whole state, the six counties in the
//      worst category now (ties broken by the last 13 weeks, then by name), each a button that picks the county, with a
//      strip of its weekly category for the past 12 months. From data/dm_weekly.json (the file the playback and Better
//      or worse use), whose county_worst is each county's worst category covering 10% or more (the dashboard's rule).
//      While Better or worse is on, its own lists take this place, as in the mock-up (dmcard.css, .change-on; a page
//      opened with change= in its address leaves the list out from the start).
//   2. The pipeline's row "Counties worse / better than 4 weeks ago | 0 / 80" becomes "Counties since 4 weeks ago |
//      72 better, none worse", counted from dm_weekly.json as Better or worse counts: a county moved when its
//      category did. (The pipeline counts by a finer score of the area in each category, so a county can be better
//      there and still D3; two counts for the same weeks side by side read as a mistake.) Only a row whose label and
//      value match exactly is rewritten, and only when the file has both weeks; otherwise it stays as it is.

const VIEW = 'dm';
const LIST_LENGTH = 6;
const RECENT_WEEKS = 13;
const NO_DROUGHT = '#E1E8EE';     // a week with no category (the mock-up's gray)
const ROW_LABEL = /^Counties worse \/ better than (\d+) weeks? ago$/;
const ROW_VALUE = /^\d+ \/ \d+$/;
const DAY_MS = 86400000;

let ctx = null;
let weekly = null;   // dm_weekly.json
let names = {};      // fips -> county name (places.json)
let block = null;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) {
    node.className = className;
  }
  if (text !== undefined) {
    node.textContent = text;
  }
  return node;
}

function shortDay(iso) {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
}

// ------------------------------------------------------------------ 1. the most severe counties
// [{ fips, name, weeks, now }] for the counties in the worst category now, worst first. A county's week is null when its
// file was late (null >= 0 is true in JavaScript, so every test here asks for a whole number).
export function mostSevere(data, countyNames) {
  const recent = (weeks) => weeks.slice(-RECENT_WEEKS).reduce((sum, k) => sum + (Number.isInteger(k) ? k : 0), 0);
  return Object.entries(data.county_worst)
    .map(([fips, weeks]) => ({ fips, name: countyNames[fips] || fips, weeks, now: weeks[weeks.length - 1] }))
    .filter((county) => Number.isInteger(county.now))
    .sort((a, b) => b.now - a.now || recent(b.weeks) - recent(a.weeks) || a.name.localeCompare(b.name))
    .slice(0, LIST_LENGTH);
}

function strip(weeks) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${weeks.length} 1`);
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  weeks.forEach((k, i) => {
    if (!Number.isInteger(k)) {
      return;   // no value that week: a gap, not the gray of no drought
    }
    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    Object.entries({ x: i, y: 0, width: 0.93, height: 1, fill: k >= 0 ? weekly.colors[k] : NO_DROUGHT })
      .forEach(([name, value]) => rect.setAttribute(name, value));
    svg.append(rect);
  });
  return svg;
}

function buildBlock() {
  const section = element('section', 'severe-list');
  section.id = 'severe-list';
  section.append(element('h3', '', 'Most severe now, past 12 months'));
  mostSevere(weekly, names).forEach((county) => {
    const button = element('button', 'severe-rank');
    button.type = 'button';
    button.dataset.fips = county.fips;
    const now = county.now >= 0 ? weekly.names[county.now] : 'No drought';
    button.title = now;
    button.setAttribute('aria-label', `${county.name}: ${now} now. Show this county`);
    button.append(element('span', 'severe-name', county.name), strip(county.weeks));
    button.addEventListener('click', () => {
      ctx.state.set({ county: county.fips });
      keepFocusOnCard();
    });
    section.append(button);
  });
  const weeks = weekly.weeks;
  section.append(element('p', 'severe-note', `Each strip is one county, week by week from ${shortDay(weeks[0])} to `
    + `${shortDay(weeks[weeks.length - 1])}: its worst category covering 10% or more. Gray: no drought.`));
  return section;
}

// Picking a county removes this list, and with it the focused button. The focus goes to the "All of Missouri" link
// at the top of the story card (as a county picked by search does), else to the headline, never to the page itself.
function keepFocusOnCard() {
  if (document.activeElement && document.activeElement !== document.body) {
    return;
  }
  const backLink = document.querySelector('#story-card .back-link');
  const hero = document.getElementById('hero');
  if (backLink && !backLink.hidden) {
    backLink.focus();
  } else if (hero) {
    hero.tabIndex = -1;
    hero.focus();
  }
}

function changeOn() {
  return new URLSearchParams(location.hash.slice(1)).has('change');
}

function draw() {
  const extra = document.getElementById('data-extra');
  const wanted = !!(weekly && extra && ctx.state.view === VIEW && ctx.state.statewide && !changeOn());
  if (!wanted) {
    block?.remove();
    block = null;
    return;
  }
  if (!block) {
    block = buildBlock();
  }
  if (block.parentNode !== extra) {
    extra.append(block);
  }
}

// ------------------------------------------------------------------ 2. the worse / better row
// How many counties are in a better and a worse category in the latest week than `back` weeks before it (-1, no
// drought, to 4, D4), or null when the file lacks that week.
export function categoryChanges(data, back) {
  const last = data.weeks.length - 1;
  const then = data.weeks.findIndex((week) => Date.parse(data.weeks[last]) - Date.parse(week) === back * 7 * DAY_MS);
  if (then < 0) {
    return null;
  }
  const steps = Object.values(data.county_worst).filter((weeks) => Number.isInteger(weeks[then]) && Number.isInteger(weeks[last]))
    .map((weeks) => weeks[last] - weeks[then]);
  return steps.length ? { better: steps.filter((n) => n < 0).length, worse: steps.filter((n) => n > 0).length,
    from: data.weeks[then], to: data.weeks[last] } : null;
}

function rewriteChangeRow(root) {
  root.querySelectorAll('tr').forEach((row) => {
    const [label, value] = row.cells;
    const found = row.cells.length === 2 && ROW_VALUE.test(value.textContent.trim()) && ROW_LABEL.exec(label.textContent.trim());
    const changes = found && categoryChanges(weekly, Number(found[1]));
    if (!changes) {
      return;
    }
    const { better, worse } = changes;
    label.textContent = `Counties since ${found[1]} ${found[1] === '1' ? 'week' : 'weeks'} ago`;
    // Short: the value column never wraps. Not "None better": the page tests take that word for a leak of the code.
    value.textContent = `${better || 'No county'} better, ${worse || 'none'} worse`;
    label.title = `Counties whose category changed from ${shortDay(changes.from)} to ${shortDay(changes.to)}`;
  });
}

// The page rewrites the numbers on every change of view or place; the row is rewritten after each.
function watchNumbers() {
  const nums = document.getElementById('nums');
  rewriteChangeRow(nums);
  new MutationObserver(() => rewriteChangeRow(nums)).observe(nums, { childList: true, subtree: true });
}

// Resolves once the styles are in (or failed to load), so the list is never drawn unstyled and then rearranged,
// which would count as a layout shift.
function addStyleSheet() {
  return new Promise((resolve) => {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = new URL('./dmcard.css', import.meta.url).href;
    link.addEventListener('load', resolve);
    link.addEventListener('error', resolve);
    document.head.append(link);
  });
}

export async function setup(context) {
  ctx = context;
  const [data, places] = await Promise.all([ctx.data.optional('dm_weekly.json'), ctx.data.optional('places.json'),
    addStyleSheet()]);
  weekly = data && data.county_worst && data.weeks ? data : null;
  Object.entries(places || {}).forEach(([fips, p]) => { names[fips] = p.county_name; });
  if (weekly) {
    watchNumbers();
  }
  ctx.state.subscribe(draw);
  window.addEventListener('hashchange', draw);
  draw();
}
