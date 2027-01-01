// Compare (Drought Monitor view only): a button labeled "Compare" (words, not an icon, so it is clear what it does)
// opens a swipe. Left of a divider the map shows a past week's
// Drought Monitor map, right of it this week's (the page's own Drought Monitor view). The reader drags the divider (mouse
// or finger, or the arrow keys once it has the keyboard focus) and picks the past week: 1 or 2 years ago, the worst week
// of each drought year, or the first map of any month since 2000. The weeks come from the daily job
// (data/compare/index.json and data/compare/<date>.geojson, made by pipeline/features/f_compare.py).
//
// How it is drawn: a second map with the page map's style (ctx.createMap) lies over the page map, cut to the part left
// of the divider with CSS clip-path. It takes no clicks or touches, so the page map keeps every hover, click and pop-up
// on both sides; every move of the page map is copied to it, and so are the selected county and the county outline
// under the pointer. On the left the tooltip names the county only, because the page's tooltip gives this week's
// category. The swipe takes over the map (ctx.exclusive): opening it ends the playback (whose button is hidden while
// the swipe is open), and Esc (after any open pop-up) ends it. The week shown is the one in the page link
// (compare=YYYY-MM-DD), which the swipe follows; the link has compare= only while the swipe is open. The date labels
// sit at the bottom beside the divider, because the county pop-up docks at the top.
// Picking any other map view or topic while the swipe is open closes it and leaves the page on the view picked; nothing
// here ever sets the view, so the page never jumps back to the Drought Monitor (a compare= link to another view just
// loses its compare=).
import { dayText, parseDay, monthName } from '../text.js';
import { fitLinkedMode } from '../map-select.js';

const VIEW = 'dm';
const PARAM = 'compare';
const FILL_OPACITY = 0.85 * (210 / 255);   // as the Drought Monitor view (map-views.js)
const KEY_STEP = 2;                         // percent of the map width per arrow key press
const KEY_STEP_LARGE = 10;                  // with Shift, and for Page Up and Page Down
const LABEL_GAP = 8;                        // pixels between a date label and the divider or the map edge
const HANDLE_HALF = 12;                     // half the divider handle's width (compare.css)
const ICON = 'M1.5 2.5h13v11h-13zM8 1v14';  // a frame split in two (replaced by the word "Compare" once made)
const LABEL = 'Compare with a past Drought Monitor map';
const BUTTON_TEXT = 'Compare';

let ctx = null;
let index = null;      // compare/index.json
let button = null;     // the "Compare" button (in the dock row, or on the map)
let parts = null;      // the swipe's elements once built: { overlay, divider, bar, picker, leftLabel, rightLabel }
let pastMap = null;    // the second map, made on first use
let percent = 50;      // the divider's place, in percent of the map width from the left
let open = false;
let opening = null;    // the building of the swipe (a promise), so two clicks never build two maps
let starting = false;  // an opening is under way (between the click and the swipe showing)
let pointerX = null;   // the pointer's distance from the map's left edge, for the tooltip

// ------------------------------------------------------------------ weeks
function weekOf(date) {
  for (const group of index.groups) {
    const week = group.weeks.find((w) => w.date === date);
    if (week) {
      return week;
    }
  }
  return null;
}

function firstWeek() {
  const group = index.groups.find((g) => g.weeks.length);
  return group ? group.weeks[0] : null;
}

const DROUGHT_YEARS = 'Worst week of each drought year';   // the group's label in compare/index.json

// "Aug 21".
function monthDay(date) {
  const d = parseDay(date);
  return `${monthName(d.month)} ${d.day}`;
}

// The picker's words for a week, short enough to read whole in the closed picker on a phone: "1 year ago, Dec 16,
// 2025", "2012: Aug 21, 100%" (the share of Missouri in severe drought or worse, which the group's label names, from
// the week's note "Aug 21, 2012: 100% in severe drought or worse"), "December 2026".
function optionText(group, week) {
  if (group.label === 'Recent') {
    return `${week.label}, ${dayText(week.date)}`;
  }
  if (group.label === DROUGHT_YEARS) {
    const share = /(\d+)%/.exec(week.note);
    return `${week.label}: ${monthDay(week.date)}${share ? `, ${share[1]}%` : ''}`;
  }
  return week.label;
}

function groupLabel(group) {
  return group.label === DROUGHT_YEARS ? `${group.label} (share in severe drought or worse)` : group.label;
}

// ------------------------------------------------------------------ the swipe's elements
function element(tag, className, text) {
  const el = document.createElement(tag);
  el.className = className;
  if (text) {
    el.textContent = text;
  }
  return el;
}

// The module's styles, in compare.css next to this file.
function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./compare.css', import.meta.url).href;
  document.head.append(link);
}

// A plain <select> with one group per kind of week: it works alike with a mouse, a finger and the keyboard, and phones
// show their own list for the 300-odd months.
function makePicker() {
  const picker = element('select', 'compare-picker');
  picker.setAttribute('aria-label', 'Past Drought Monitor map, shown left of the divider');
  index.groups.filter((g) => g.weeks.length).forEach((group) => {
    const optgroup = document.createElement('optgroup');
    optgroup.label = groupLabel(group);
    group.weeks.forEach((week) => {
      const option = document.createElement('option');
      option.value = week.date;
      option.textContent = optionText(group, week);
      option.title = week.note;   // the week in full on hover: "Aug 21, 2012: 100% in severe drought or worse"
      optgroup.append(option);
    });
    picker.append(optgroup);
  });
  picker.addEventListener('change', () => showWeek(picker.value));
  return picker;
}

function makeDivider() {
  const divider = element('div', 'compare-divider');
  divider.tabIndex = 0;
  divider.setAttribute('role', 'slider');
  divider.setAttribute('aria-label', 'Divider between the past map and this week\'s map');
  divider.setAttribute('aria-valuemin', '0');
  divider.setAttribute('aria-valuemax', '100');
  // Only the handle is grabbed: the line itself lets clicks through to the map and its buttons (the playback button
  // sits under it when the divider is in the middle).
  const handle = element('span', 'compare-handle');
  handle.addEventListener('pointerdown', onPointerDown);
  handle.addEventListener('pointermove', onPointerMove);
  handle.addEventListener('pointerup', onPointerUp);
  handle.addEventListener('pointercancel', onPointerUp);
  divider.append(handle);
  divider.addEventListener('keydown', onKeyDown);
  return divider;
}

function makeParts() {
  const wrap = ctx.map.getContainer().parentElement;
  const overlay = element('div', 'compare-map');
  overlay.setAttribute('aria-hidden', 'true');   // a picture of the past map; the picker and the labels say the dates
  const leftLabel = element('div', 'compare-label');
  const rightLabel = element('div', 'compare-label', dayText(index.now) || 'Not available');
  const bar = element('div', 'compare-bar shadow');
  bar.setAttribute('role', 'group');
  bar.setAttribute('aria-label', LABEL);
  const picker = makePicker();
  const close = element('button', 'compare-close', 'Close');
  close.type = 'button';
  close.setAttribute('aria-label', 'Close the comparison');
  close.addEventListener('click', () => {
    closeCompare();
    button.focus();
  });
  bar.append(picker, close);
  const divider = makeDivider();
  // Right after the page map, so the past map lies over it and under the map buttons.
  ctx.map.getContainer().after(overlay);
  wrap.append(leftLabel, rightLabel, divider, bar);
  return { overlay, divider, bar, picker, leftLabel, rightLabel };
}

// ------------------------------------------------------------------ the second map
// The page map's own style, so the left part looks exactly like the right; the past week's shapes go where the
// Drought Monitor view's shapes go (under the rivers, roads, county lines and labels).
async function makePastMap() {
  const map = await ctx.createMap(parts.overlay, { interactive: false });
  map.addSource('compare-dm', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
  map.addLayer({
    id: 'compare-dm',
    type: 'fill',
    source: 'compare-dm',
    // Higher categories draw on top, as in the Drought Monitor view.
    layout: { 'fill-sort-key': ['get', 'cls'] },
    paint: { 'fill-color': ['get', 'color'], 'fill-opacity': FILL_OPACITY },
  }, 'playback');
  return map;
}

// Every move of the page map (a drag, a zoom, the zoom buttons, "Zoom to") is copied to the past map at once.
function followPageMap() {
  if (open && pastMap) {
    pastMap.jumpTo({ center: ctx.map.getCenter(), zoom: ctx.map.getZoom() });
  }
}

// The page map draws the selected county and the county outline under the pointer, but the past map covers them on
// the left: copy them.
async function copySelection() {
  if (!open || !pastMap) {
    return;
  }
  ['selection-fill', 'selection-line'].forEach((id) => pastMap.setFilter(id, ctx.map.getFilter(id)));
  pastMap.setPaintProperty('mask', 'fill-opacity', ctx.map.getPaintProperty('mask', 'fill-opacity'));
  pastMap.getSource('mask').setData(await ctx.map.getSource('mask').getData());
}

function copyHover(fips) {
  if (!pastMap) {
    return;
  }
  pastMap.removeFeatureState({ source: 'counties' });
  if (open && fips) {
    pastMap.setFeatureState({ source: 'counties', id: fips }, { hover: true });
  }
}

// ------------------------------------------------------------------ the divider and the labels
function mapWidth() {
  return ctx.map.getContainer().clientWidth;
}

function dividerX() {
  return Math.round((mapWidth() * percent) / 100);
}

// Each date label sits near the bottom, beside the divider on its own side; a label whose side is too narrow for
// it is left out.
function placeLabels(x) {
  const { leftLabel, rightLabel } = parts;
  const width = mapWidth();
  // Shown first, because a hidden label has no width to measure.
  leftLabel.hidden = false;
  rightLabel.hidden = false;
  leftLabel.hidden = x < leftLabel.offsetWidth + 2 * LABEL_GAP;
  rightLabel.hidden = width - x < rightLabel.offsetWidth + 2 * LABEL_GAP;
  leftLabel.style.left = `${x - LABEL_GAP - leftLabel.offsetWidth}px`;
  rightLabel.style.left = `${x + LABEL_GAP}px`;
}

function describeDivider() {
  const words = `${parts.leftLabel.textContent} on the left, ${parts.rightLabel.textContent} on the right`;
  parts.divider.setAttribute('aria-valuenow', String(Math.round(percent)));
  parts.divider.setAttribute('aria-valuetext', `${Math.round(percent)}%: ${words}`);
}

function placeDivider(newPercent) {
  percent = Math.min(100, Math.max(0, newPercent));
  const x = dividerX();
  const width = mapWidth();
  parts.overlay.style.clipPath = `inset(0 ${width - x}px 0 0)`;
  parts.divider.style.left = `${x}px`;
  // At either edge of the map the handle shifts inward, so all of it stays on the map and can be grabbed.
  const shift = Math.max(0, HANDLE_HALF - x) - Math.max(0, x + HANDLE_HALF - width);
  parts.divider.firstChild.style.transform = shift ? `translateX(${shift}px)` : '';
  placeLabels(x);
  describeDivider();
}

function percentAt(clientX) {
  const box = ctx.map.getContainer().getBoundingClientRect();
  return ((clientX - box.left) / box.width) * 100;
}

// Mouse, finger and pen all arrive as pointer events; capturing the pointer keeps the drag going when it leaves the
// small handle.
function onPointerDown(event) {
  event.preventDefault();
  event.currentTarget.setPointerCapture(event.pointerId);
  parts.divider.classList.add('dragging');
}

function onPointerMove(event) {
  if (event.currentTarget.hasPointerCapture(event.pointerId)) {
    placeDivider(percentAt(event.clientX));
  }
}

function onPointerUp(event) {
  if (event.currentTarget.hasPointerCapture(event.pointerId)) {
    event.currentTarget.releasePointerCapture(event.pointerId);
  }
  parts.divider.classList.remove('dragging');
}

// Arrow keys move the divider. preventDefault keeps the page's own Left/Right shortcut (the next map view) from firing.
function onKeyDown(event) {
  const step = event.shiftKey ? KEY_STEP_LARGE : KEY_STEP;
  const moves = {
    ArrowLeft: percent - step,
    ArrowDown: percent - step,
    ArrowRight: percent + step,
    ArrowUp: percent + step,
    PageDown: percent - KEY_STEP_LARGE,
    PageUp: percent + KEY_STEP_LARGE,
    Home: 0,
    End: 100,
  };
  if (event.key in moves) {
    event.preventDefault();
    placeDivider(moves[event.key]);
  }
}

// ------------------------------------------------------------------ the tooltip
// On the left the county's category in the usual tooltip would be this week's; there it names the county only.
function hoverText({ kind, properties }) {
  if (!open || kind !== 'county' || pointerX === null || pointerX >= dividerX()) {
    return null;
  }
  return { title: properties.county_name || properties.county || '', line: '' };
}

// ------------------------------------------------------------------ showing a week
async function showWeek(date) {
  const week = weekOf(date) || firstWeek();
  parts.picker.value = week.date;
  parts.leftLabel.textContent = dayText(week.date);
  ctx.state.setParam(PARAM, week.date);
  try {
    pastMap.getSource('compare-dm').setData(await ctx.data.load(week.file));
  } catch (error) {
    parts.leftLabel.textContent = 'Not available';
    console.warn(`The Drought Monitor map of ${week.date} could not be loaded.`, error);
  }
  if (!open) {
    return;   // closed while the week was loading
  }
  placeLabels(dividerX());
  describeDivider();
}

// ------------------------------------------------------------------ opening and closing
function setButton() {
  if (button) {
    button.hidden = ctx.state.view !== VIEW;
    button.setAttribute('aria-pressed', String(open));
  }
}

function showParts(shown) {
  Object.values(parts).forEach((el) => { el.hidden = !shown; });
}

async function build() {
  parts = makeParts();
  showParts(false);
  pastMap = await makePastMap();
  // For the automated tests, as main.js does with the page map (window.droughtMap).
  window.droughtCompareMap = pastMap;
}

// date: the week to show first (from the page link); otherwise the one shown last, else "1 year ago".
async function openCompare(date) {
  if (open || starting || !ctx.map || ctx.state.view !== VIEW) {
    return;
  }
  starting = true;
  if (!opening) {
    opening = build();
  }
  await opening;
  starting = false;
  if (ctx.state.view !== VIEW) {
    dropParam();   // the view changed while the past map was being made
    return;
  }
  ctx.exclusive.claim(closeCompare);   // ends the playback, if it is running
  open = true;
  ctx.map.getContainer().parentElement.classList.add('comparing');
  document.body.classList.add('comparing');   // for parts outside the map, such as the look-back in the bottom dock
  showParts(true);
  ctx.setHoverText(hoverText);
  pastMap.resize();
  followPageMap();
  placeDivider(percent);
  setButton();
  await copySelection();
  await showWeek(date || parts.picker.value);
}

// Returns true when the swipe was open.
function closeCompare() {
  if (!open) {
    return false;
  }
  open = false;
  ctx.exclusive.release();
  ctx.map.getContainer().parentElement.classList.remove('comparing');
  document.body.classList.remove('comparing');
  showParts(false);
  ctx.setHoverText(null);
  copyHover(null);
  ctx.state.setParam(PARAM, null);
  setButton();
  return true;
}

// The page link names a week only while the swipe is open.
function dropParam() {
  if (ctx.state.param(PARAM) !== null) {
    ctx.state.setParam(PARAM, null);
  }
}

// The swipe follows the address, so it always shows the week the address names: a compare= link pasted into the open
// tab, and Back and Forward. An address without compare=, or in another view, closes it; a week the picker does not
// offer shows "1 year ago" (and the address says so), as a link does when the page opens.
function followAddress() {
  const wanted = ctx.state.param(PARAM);
  if (!wanted || ctx.state.view !== VIEW) {
    closeCompare();
    dropParam();
    return;
  }
  if (!open) {
    openCompare(wanted);
  } else if (wanted !== parts.picker.value) {
    showWeek(wanted);
  }
}

function toggle() {
  if (open) {
    closeCompare();
  } else {
    openCompare();
  }
}

// ------------------------------------------------------------------ page hooks
export async function setup(theCtx) {
  ctx = theCtx;
  if (!ctx.map) {
    dropParam();
    return;
  }
  index = await ctx.data.optional('compare/index.json');
  if (!index || !firstWeek()) {
    index = null;
    dropParam();
    return;
  }
  addStyleSheet();
  const map = ctx.map;
  map.on('move', followPageMap);
  map.on('resize', () => {
    if (open) {
      pastMap.resize();
      placeDivider(percent);
    }
  });
  map.on('mousemove', 'counties-fill', (event) => copyHover(event.features[0] ? event.features[0].id : null));
  map.on('mouseleave', 'counties-fill', () => copyHover(null));
  // pointermove comes before the map's own mousemove, so the tooltip knows the side the pointer is on.
  map.getContainer().addEventListener('pointermove', (event) => {
    pointerX = event.clientX - map.getContainer().getBoundingClientRect().left;
  });
  map.getContainer().addEventListener('pointerleave', () => { pointerX = null; });
  // state.js reads the address first (it listened first), so ctx.state.param already has the new week.
  window.addEventListener('hashchange', followAddress);
  window.addEventListener('popstate', followAddress);
  ctx.state.subscribe((state, changed) => {
    if (changed.view && state.view !== VIEW) {
      closeCompare();
      dropParam();
    }
    if (changed.view) {
      setButton();
    }
    if (changed.county) {
      // map-select.js has drawn the new selection on the page map by now (it subscribed first)
      copySelection();
    }
  });
}

// The Compare button: a word, not an icon. In the 1A v4 layout it sits in the bottom dock's button row (#dock-modes)
// beside the look-back; without that row it joins the map's top-right tools. The dock row may be drawn again by the
// page, so the button is put back whenever it goes missing from it.
function makeButton(theCtx) {
  const row = document.getElementById('dock-modes');
  let made = null;
  if (row) {
    made = document.createElement('button');
    made.type = 'button';
    made.addEventListener('click', toggle);
    row.append(made);
    new MutationObserver(() => {
      if (!made.isConnected) {
        row.append(made);
      }
    }).observe(row, { childList: true });
  } else {
    made = theCtx.addMapControl({ icon: ICON, label: LABEL, onClick: toggle });
  }
  if (made) {
    made.classList.add('compare-button');
    made.textContent = BUTTON_TEXT;
    made.title = LABEL;
    made.removeAttribute('aria-label');   // the word on the button is its name
  }
  return made;
}

// A page link with compare=YYYY-MM-DD in the Drought Monitor view opens the swipe at that week once the button is
// there; in another view the parameter is dropped.
export function mapControls(theCtx) {
  if (!index) {
    return [];
  }
  button = makeButton(theCtx);
  setButton();
  const linked = ctx.state.param(PARAM);
  if (linked && ctx.state.view === VIEW) {
    openCompare(linked).then(fitLinkedMode);
  } else {
    dropParam();
  }
  return [];
}
