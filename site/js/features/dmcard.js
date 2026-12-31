// Drought Monitor, right card (from the approved mock-up 1A v4):
//   1. "Most severe now, past 12 months": on the Drought Monitor view for the whole state, the six counties in the
//      worst category now (ties broken by the last 13 weeks, then by name), each a button that picks the county, with a
//      strip of its weekly category for the past 12 months. From data/dm_weekly.json (the file the playback and Better
//      or worse use), whose county_worst is each county's worst category covering 10% or more (the dashboard's rule).
//      While Better or worse is on, its own lists take this place, as in the mock-up (dmcard.css, .change-on; a page
//      opened with change= in its address leaves the list out from the start).
//   2. The pipeline's row "Counties worse / better than 4 weeks ago | 0 / 83" reads as the mock-up words it,
//      "Counties since 4 weeks ago | 83 better, 0 worse", with the pipeline's own words as the row's tooltip.
//      Only a row whose label and value match exactly is rewritten; anything else is left as the pipeline wrote it.

const VIEW = 'dm';
const LIST_LENGTH = 6;
const RECENT_WEEKS = 13;
const NO_DROUGHT = '#E1E8EE';     // a week with no category (the mock-up's gray)
const ROW_LABEL = /^Counties worse \/ better than (\d+) weeks? ago$/;
const ROW_VALUE = /^(\d+) \/ (\d+)$/;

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
// [{ fips, name, weeks, now }] for the counties in the worst category now, worst first.
export function mostSevere(data, countyNames) {
  const recent = (weeks) => weeks.slice(-RECENT_WEEKS).reduce((sum, k) => sum + k, 0);
  return Object.entries(data.county_worst)
    .map(([fips, weeks]) => ({ fips, name: countyNames[fips] || fips, weeks, now: weeks[weeks.length - 1] }))
    .sort((a, b) => b.now - a.now || recent(b.weeks) - recent(a.weeks) || a.name.localeCompare(b.name))
    .slice(0, LIST_LENGTH);
}

function strip(weeks) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${weeks.length} 1`);
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  weeks.forEach((k, i) => {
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
// "Counties worse / better than 4 weeks ago | 0 / 83" -> "Counties since 4 weeks ago | 83 better, 0 worse" (mock-up v4).
export function rewriteChangeRow(root) {
  root.querySelectorAll('tr').forEach((row) => {
    const cells = row.cells;
    if (cells.length !== 2) {
      return;
    }
    const label = ROW_LABEL.exec(cells[0].textContent.trim());
    const value = ROW_VALUE.exec(cells[1].textContent.trim());
    if (!label || !value) {
      return;
    }
    const [, weeks] = label;
    const [, worse, better] = value;
    // The pipeline's words stay readable as the tooltip of both cells (project rule: pipeline text is shown as written).
    const pipelineWords = `${label[0]}: ${value[0]}`;
    cells[0].textContent = `Counties since ${weeks} ${weeks === '1' ? 'week' : 'weeks'} ago`;
    cells[1].textContent = `${better} better, ${worse} worse`;
    cells[0].title = pipelineWords;
    cells[1].title = pipelineWords;
  });
}

function watchNumbers() {
  const nums = document.getElementById('nums');
  if (!nums) {
    return;
  }
  rewriteChangeRow(nums);
  // The page rewrites the numbers on every change of view or place; the row is rewritten after each.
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
  watchNumbers();
  const [data, places] = await Promise.all([ctx.data.optional('dm_weekly.json'), ctx.data.optional('places.json'),
    addStyleSheet()]);
  weekly = data && data.county_worst && data.weeks ? data : null;
  Object.entries(places || {}).forEach(([fips, p]) => { names[fips] = p.county_name; });
  ctx.state.subscribe(draw);
  window.addEventListener('hashchange', draw);
  draw();
}
