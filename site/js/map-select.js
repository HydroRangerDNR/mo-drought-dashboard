// County selection on the map: a click on a county selects it (a navy outline with a thin white halo; the county keeps
// its colors) and the story card, the data card and the chart switch to it; there is no county pop-up, since the cards
// already say everything about it. A link at the top of the story card, "All of Missouri", returns to statewide.
// A click on a streamgage or well shows the site's pop-up (with its hydrographs; the county is its second page) and
// selects the county. A click on a point of a "points" map view does the same when the point names its county (fips),
// and otherwise shows the point alone; points stacked on one spot are all in the pop-up, newest first, before the
// county. A click outside Missouri, the Clear selection button, the "All of Missouri" link, or a second click on the
// selected county returns to statewide.
// The map stays where the user left it on these clicks (the owner's rule), with one exception on a narrow map (a phone):
// a picked county that the cards now cover is moved just clear of them (keepPickedClear). On a desktop the pop-up lies over the data card (the right card),
// as wide as it, and ends above the chart dock, so it covers neither the map's open area nor the chart; a cyan ring marks
// the clicked site while its pop-up is open, and a light white veil fades everything outside the selected county.
// Otherwise only an explicit request moves the map: the pop-up's "Zoom to" and "Pan to" buttons, the Zoom to selection
// button, and a gentle pan after a search or "Use my location" when the place is not on screen.
// On a narrow map (a phone, under 600 px wide) the pop-up is a bottom sheet over the lower part of the map instead (at
// most 45% of its height); so is it on a wider map when the data card's place would cover the clicked point. When the
// clicked point would be under the sheet, the map moves up just far enough to show it above the sheet (a short, gentle
// pan, at once with reduced motion; never a zoom). A pop-up never covers what was clicked.
import { state, setState, isStatewide, onStateChange } from './state.js';
import {
  openPopup, closePopup, popupFips, siteContent, pointContent, sheetHeight,
} from './popup.js';
import { countyLines } from './view-words.js';
import { pointsAt, pickedKind, openMap } from './map-hover.js';
import { chartSettled } from './chart-panel.js';
import { pointFeature } from './map-views.js';
import { refitHomeIfUnmoved } from './map-setup.js';
import { mapHolder } from './exclusive.js';
import { loadJSON } from './data.js';
import { mountHydrographs } from './hydrographs.js';
import { maskAround, boundsOf, EMPTY } from './geo.js';
import { isMissing } from './text.js';
import { CardGroup, addSpecCards } from './cards.js';

const MASK_OPACITY = 0.2;
const SHEET_BELOW_WIDTH = 600; // px: a map narrower than this shows the pop-up as a bottom sheet
const SHEET_SHARE = 0.45; // the sheet's greatest height, as a share of the map's height (map.css .sheet)
const SHEET_GAP = 24; // px kept clear between a tapped point and the top of the sheet
const SHEET_PAN_MS = 300;

let map = null;
let meta = null;
let countyByFips = new Map();
let reducedMotion = false;
let maskTimer = null;
// Cards that feature modules add under a site's or point's pop-up text (features.js); none until setupSelection.
let extraCards = { mount: () => () => {}, wide: () => false };

// The county page of a site's pop-up says what the map view on screen says of the county (view-words.js).
function countyContent(props) {
  const body = document.createDocumentFragment();
  const lines = countyLines(props, null);
  body.append(...(lines.length ? lines : ['No county value in this map view.']));
  return body;
}

function countyItem(feature) {
  const props = feature.properties;
  return {
    kind: 'county',
    title: props.county_name || props.county || '',
    props,
    content: () => countyContent(props),
    bounds: Array.isArray(props.bbox) && props.bbox.length === 4 ? props.bbox : boundsOf(feature.geometry),
  };
}

// kind: 'gage' or 'well'.
function siteItem(feature, kind) {
  const props = feature.properties;
  return {
    kind,
    title: props.site_name || '',
    props,
    content: () => siteContent(props, kind),
    // The hydrographs go under the text (and any cards of feature modules under them); the pop-up is wider for them.
    wide: true,
    mount: (body) => {
      const undoCharts = mountHydrographs(body, props, kind);
      const undoCards = extraCards.mount(body, {
        kind, view: state.view, properties: props, lngLat: feature.geometry.coordinates,
      });
      return () => {
        undoCharts();
        undoCards();
      };
    },
    lngLat: feature.geometry.coordinates,
  };
}

// A point of a "points" map view (found on the map in the layer "view-<key>"). Its pop-up reads the point as the
// view's file has it, since a feature found on the map has its list of lines turned into text.
function pointItem(picked) {
  const key = picked.layer.id.replace(/^view-/, '');
  const feature = pointFeature(key, picked.id ?? picked.properties.id) || picked;
  const props = feature.properties;
  return {
    kind: 'point',
    view: key,
    title: isMissing(props.name) ? '' : String(props.name),
    props,
    content: () => pointContent(props),
    // Wide when the view's feature module adds cards to its points' pop-ups.
    wide: extraCards.wide(key),
    mount: (body) => extraCards.mount(body, {
      kind: 'point', view: key, properties: props, lngLat: feature.geometry.coordinates,
    }),
    lngLat: feature.geometry.coordinates,
    // The cyan ring sits just outside the symbol, as it does around a streamgage (9 px around a 6.7 px symbol).
    ringRadius: (props.symbol_radius || 6.7) + 2.3,
  };
}

// The original county feature (full geometry, not the tile-clipped copy that queryRenderedFeatures returns).
function countyFeature(fips) {
  return countyByFips.get(fips) || null;
}

function isNarrowMap() {
  return map.getContainer().clientWidth < SHEET_BELOW_WIDTH;
}

// Where the pop-up docks (in map pixels of the clicked or chosen point): over the data card, as wide as it, when that
// does not cover the point (the card itself takes clicks, so a point clicked on the map is beside it unless the card is
// hidden); otherwise over the story card on the left, at the same width; and when neither side is clear, and on a
// narrow map, as a bottom sheet (see keepAboveSheet). Without a data card on the page (a layout without the cards) the
// usual widths apply: 400 px for a pop-up with charts or cards, 272 px otherwise.
// Returns { side: 'left' | 'right' | 'sheet', width (px, or null for the usual width) }.
const NARROWEST_POPUP = 260;

// The docked pop-up's distance from the map's left or right edge: the cards' margin (--gap in layout.css).
function popupEdge() {
  const gap = parseFloat(getComputedStyle(map.getContainer()).getPropertyValue('--gap'));
  return Number.isFinite(gap) ? gap : 15;
}

// The width of the data card as drawn, or 0 when it is not on screen.
function dataCardWidth() {
  const card = document.getElementById('data-card');
  return card && card.offsetParent ? card.getBoundingClientRect().width : 0;
}

function dockFor(point, wide) {
  if (isNarrowMap()) {
    return { side: 'sheet', width: null };
  }
  const mapWidth = map.getContainer().clientWidth;
  const cardWidth = dataCardWidth();
  const width = Math.max(NARROWEST_POPUP, Math.min(cardWidth || (wide ? 400 : 272), mapWidth - 80));
  const edge = popupEdge();
  const clear = 20; // px kept between the pop-up and the point
  if (point.x < mapWidth - edge - width - clear) {
    return { side: 'right', width: cardWidth ? Math.round(width) : null };
  }
  if (point.x > edge + width + clear) {
    return { side: 'left', width: cardWidth ? Math.round(width) : null };
  }
  return { side: 'sheet', width: null };
}

// The height the bottom sheet takes (px): a pop-up with charts or cards grows to the sheet's full height as they load,
// so that height is kept clear for it from the start; a short one (a point with a few lines) covers only its own
// height.
function sheetCover(item) {
  const full = map.getContainer().clientHeight * SHEET_SHARE;
  return item && (item.mount || item.wide) ? full : Math.min(full, sheetHeight());
}

// After a pop-up opens as a bottom sheet (dock side 'sheet'): if the clicked point (map pixels) is under the sheet,
// or too close to its top, move the map up just enough to show the point above it.
function keepAboveSheet(point, item, dock) {
  if (dock.side !== 'sheet' || !point) {
    return;
  }
  const clearBottom = map.getContainer().clientHeight - sheetCover(item) - SHEET_GAP;
  const below = point.y - clearBottom;
  if (below > 0) {
    map.panBy([0, below], { duration: duration(SHEET_PAN_MS) });
  }
}

function onMapClick(event) {
  const picked = pointsAt(event.point)[0];
  const hit = map.queryRenderedFeatures(event.point, { layers: ['counties-fill'] })[0];
  if (picked) {
    const kind = pickedKind(picked);
    if (kind === 'point') {
      openPoints(event, picked);
      return;
    }
    // A streamgage or well belongs to a county: its own, or the one under it.
    const item = siteItem(picked, kind);
    const fips = picked.properties.fips || (hit && hit.properties.fips);
    const county = isMissing(fips) ? null : countyFeature(String(fips));
    const dock = dockFor(event.point, true);
    openPopup([item, county && countyItem(county)], { returnFocus: map.getCanvas(), dock });
    keepAboveSheet(event.point, item, dock);
    ringSite(item.lngLat);
    if (county) {
      setState({ fips: county.properties.fips });
    }
    return;
  }
  ringSite(null);
  if (!hit) {
    closePopup();
    setState({ fips: meta.statewide_fips });
    return;
  }
  const fips = hit.properties.fips;
  if (fips === state.fips) {
    // A second click on the selected county returns to statewide.
    closePopup();
    setState({ fips: meta.statewide_fips });
    return;
  }
  // The cards switch to the county; a site's pop-up from an earlier click is about another place, so it closes.
  closePopup();
  setState({ fips });
}

// Points of a points view can sit on one spot (a station that reports every week from the same place): the pop-up
// pages through every point under the click, newest first (by their `date`, when the data gives one), and then the
// county of the first one. A click on a single point is the same with one point.
function newestFirst(a, b) {
  const time = (item) => Date.parse(item.props.date);
  const ta = time(a);
  const tb = time(b);
  if (Number.isNaN(ta) || Number.isNaN(tb)) {
    return Number.isNaN(ta) - Number.isNaN(tb); // dated points first; otherwise as in the file
  }
  return tb - ta;
}

function openPoints(event, picked) {
  const seen = new Set();
  const items = pointsAt(event.point)
    .filter((f) => f.layer.id === picked.layer.id)
    .map(pointItem)
    .filter((item) => !seen.has(String(item.props.id)) && seen.add(String(item.props.id)))
    .sort(newestFirst);
  const top = items[0];
  // A point is in a county only when its data names one (a point outside Missouri has none).
  const fips = top.props.fips;
  const county = isMissing(fips) ? null : countyFeature(String(fips));
  const dock = dockFor(event.point, Boolean(top.wide));
  openPopup([...items, county && countyItem(county)], { returnFocus: map.getCanvas(), dock });
  ringSite(top.lngLat, top.ringRadius);
  if (county) {
    setState({ fips: county.properties.fips });
  }
  keepAboveSheet(event.point, top, dock);
}

// ------------------------------------------------------------------ highlight and veil
function setHighlight(fips) {
  const filter = ['==', ['get', 'fips'], fips || ''];
  map.setFilter('selection-fill', filter);
  map.setFilter('selection-line', filter);
}

function setMask(feature) {
  clearTimeout(maskTimer);
  const source = map.getSource('mask');
  if (feature) {
    source.setData(maskAround(feature.geometry));
    map.setPaintProperty('mask', 'fill-opacity', MASK_OPACITY);
  } else {
    map.setPaintProperty('mask', 'fill-opacity', 0);
    maskTimer = setTimeout(() => source.setData(EMPTY), reducedMotion ? 0 : 250);
  }
}

function followSelection(s, changed) {
  if (!changed.fips) {
    return;
  }
  const feature = isStatewide() ? null : countyFeature(s.fips);
  setHighlight(feature ? s.fips : null);
  setMask(feature);
  showBackLink(Boolean(feature));
  if (!popupFips().includes(s.fips)) {
    closePopup();
  }
}

// ------------------------------------------------------------------ the picked county stays in sight
// On a phone, picking a county changes the cards: a longer headline makes the top card taller, and the tool card gains
// a row. When the county is then under one of them, the map moves just far enough to clear it, in one short pan without a
// zoom; the county picked next starts from where the map was before.
const CLEAR_PX = 6;      // px kept free around the county
const SETTLE_MS = 120;   // the cards have their new heights by then (headline.js writes its lines a moment later)
let nudge = { x: 0, y: 0, center: null };   // the pan now in effect, and the map's center with it

// The shortest move [x, y] that brings a box into the open map, clear of the parts floating on it; [0, 0] when it is
// clear already, or when nowhere is (a county larger than the open map, after a zoom).
function clearingMove(box, { open, taken }) {
  const shared = (a, b) => Math.min(a.right, b.right) > Math.max(a.left, b.left) && Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top);
  const fits = ([x, y]) => {
    const moved = { left: box.left + x, right: box.right + x, top: box.top + y, bottom: box.bottom + y };
    return moved.left >= open.left && moved.right <= open.right && moved.top >= open.top && moved.bottom <= open.bottom
      && !taken.some((part) => shared(moved, part));
  };
  const xs = [0, open.left - box.left, open.right - box.right, ...taken.flatMap((t) => [t.left - box.right, t.right - box.left])];
  const ys = [0, open.top - box.top, open.bottom - box.bottom, ...taken.flatMap((t) => [t.top - box.bottom, t.bottom - box.top])];
  const moves = xs.flatMap((x) => ys.map((y) => [x, y])).filter(fits);
  return moves.sort((a, b) => Math.hypot(...a) - Math.hypot(...b))[0] || [0, 0];
}

async function keepPickedClear() {
  if (!isNarrowMap()) {
    return;   // on a wider map a click never moves the map
  }
  const { fips } = state;
  await chartSettled();
  await new Promise((resolve) => { setTimeout(resolve, SETTLE_MS); });
  if (state.fips !== fips || popupFips().length) {
    return;   // another place by now, or a site's pop-up, which has its own rule (keepAboveSheet)
  }
  if (map.isMoving()) {      // a search brings its county on screen first; a reader who drags the map decides alone
    map.once('moveend', (event) => event.originalEvent || keepPickedClear());
    return;
  }
  const center = map.getCenter();
  const still = nudge.center && Math.abs(center.lng - nudge.center.lng) + Math.abs(center.lat - nudge.center.lat) < 1e-6;
  const was = still ? nudge : { x: 0, y: 0 };
  const county = countyFeature(fips);
  let want = [0, 0];
  if (county) {
    const [west, south, east, north] = countyItem(county).bounds;
    const a = map.project([west, north]);
    const b = map.project([east, south]);
    // Where the county would be without the pan in effect.
    want = clearingMove({
      left: a.x - was.x - CLEAR_PX, top: a.y - was.y - CLEAR_PX, right: b.x - was.x + CLEAR_PX, bottom: b.y - was.y + CLEAR_PX,
    }, openMap());
  }
  const [x, y] = want;
  if (x === was.x && y === was.y) {
    return;
  }
  map.once('moveend', () => {
    nudge = { x, y, center: map.getCenter() };
    if (isStatewide()) {
      refitHome();   // back where it was: the open map may have another height by now
    }
  });
  map.panBy([was.x - x, was.y - y], { duration: duration(SHEET_PAN_MS) }, { showsPicked: true });
}

// The open map changes height with the words in the cards (a longer headline, a chart's key), most of all on a phone.
// While the map shows the opening view and no county has been picked on it, Missouri is fitted into the new space, so no
// card lies over the state's edge. (Once a county is picked the map stays, but for keepPickedClear.)
// Compare, Better or worse and the look-back (exclusive.js) change the cards too, but never the place shown: the map is
// fitted again only once it is given back, when the cards, and so the space, are as before. A window of a new size (a
// tablet turned) is not the mode's doing, and is fitted at once. The guided tour holds the map as well, but it goes from
// map view to map view, each with its own space.
let pickedHere = false;
let fittedWindow = '';   // the window's size at the last fit

function refitHome() {
  const { clientWidth, clientHeight } = document.documentElement;
  const windowNow = `${clientWidth} x ${clientHeight}`;
  const holder = mapHolder();
  if (!holder || holder === 'tour' || windowNow !== fittedWindow) {
    fittedWindow = windowNow;
    refitHomeIfUnmoved(map, meta.bbox);
  }
}

// For a link that opens the page in Compare or Better or worse: the reader has seen no other place yet, so Missouri is
// fitted once into the space that mode's cards leave.
export async function fitLinkedMode() {
  await chartSettled();
  await new Promise((resolve) => { setTimeout(resolve, SETTLE_MS); });
  if (!pickedHere) {
    refitHomeIfUnmoved(map, meta.bbox);
  }
}

function followOpenMap() {
  const open = document.getElementById('map-open');
  if (!open || !('ResizeObserver' in window)) {
    return;
  }
  let wait = null;
  new ResizeObserver(() => {
    clearTimeout(wait);
    wait = setTimeout(() => pickedHere || refitHome(), SETTLE_MS);
  }).observe(open);
}

// ------------------------------------------------------------------ "All of Missouri" link
// At the top of the story card while a county is selected; it returns to statewide, as the Clear selection button
// does. Without a story card on the page (a layout without the cards) there is no link; Clear selection remains.
let backLink = null;
let backLinkReturn = null; // the button a search or "Use my location" pick came from

function setupBackLink() {
  const card = document.getElementById('story-card');
  if (!card) {
    return;
  }
  backLink = document.createElement('button');
  backLink.type = 'button';
  backLink.className = 'back-link';
  backLink.hidden = true;
  const arrow = document.createElement('span');
  arrow.setAttribute('aria-hidden', 'true');
  arrow.textContent = '<';
  const rest = document.createElement('span');
  rest.className = 'back-link-rest';     // left out of view in a low window (layout.css), where the link is "< Missouri"
  rest.textContent = 'All of ';
  const words = document.createElement('span');
  words.append(rest, 'Missouri');
  backLink.append(arrow, words);
  backLink.addEventListener('click', () => {
    // Pressed on purpose: the focus goes on to the statewide headline under the link, not back to search.
    backLinkReturn = null;
    closePopup();
    setState({ fips: meta.statewide_fips });
  });
  card.prepend(backLink);
}

// Where the focus goes when the link hides while it has the focus: the button the county was chosen from (search or
// "Use my location", so Esc after a search lands back on search), else the statewide headline.
function focusAfterBackLink() {
  const hero = document.getElementById('hero');
  const target = backLinkReturn && backLinkReturn.isConnected ? backLinkReturn : hero;
  backLinkReturn = null;
  if (target === hero && hero && !hero.hasAttribute('tabindex')) {
    hero.tabIndex = -1;
  }
  if (target) {
    target.focus({ preventScroll: true });
  }
}

function showBackLink(show) {
  if (!backLink) {
    return;
  }
  // Hiding the focused link would drop the focus to the page itself.
  if (!show && document.activeElement === backLink) {
    focusAfterBackLink();
  }
  backLink.hidden = !show;
}

// ------------------------------------------------------------------ camera, only when the user asks
function duration(ms) {
  return reducedMotion ? 0 : ms;
}

// The pan (px) that brings the box [west, south, east, north] wholly into the top `clearHeight` px of the map (or
// centers it there when it is too big to fit), and the box's center on the map after that pan. Never zooms.
function panFor([w, s, e, n], clearHeight) {
  const a = map.project([w, n]);
  const b = map.project([e, s]);
  const margin = 20;
  const shift = (low, high, max) => {
    if (high - low > max - 2 * margin) return max / 2 - (low + high) / 2;
    if (low < margin) return margin - low;
    if (high > max - margin) return max - margin - high;
    return 0;
  };
  const dx = shift(a.x, b.x, map.getContainer().clientWidth);
  const dy = shift(a.y, b.y, clearHeight);
  return { dx, dy, center: { x: (a.x + b.x) / 2 + dx, y: (a.y + b.y) / 2 + dy } };
}

// After a search or "Use my location": if the box is not wholly on the map, pan just far enough to bring it in, in
// one move; when the pop-up will be a bottom sheet, into the part of the map above the sheet. Returns where the
// pop-up docks. wide: a site's pop-up.
function bringIntoView(bbox, wide) {
  const height = map.getContainer().clientHeight;
  let pan = panFor(bbox, height);
  const dock = dockFor(pan.center, wide);
  if (dock.side === 'sheet') {
    pan = panFor(bbox, height * (1 - SHEET_SHARE));
  }
  if (pan.dx || pan.dy) {
    map.panBy([-pan.dx, -pan.dy], { duration: duration(600) });
  }
  return dock;
}

// Fits a county on the map; in the part above the bottom sheet when the pop-up is one.
function fitCounty(bounds) {
  const padding = { top: 40, right: 40, left: 40, bottom: 40 + sheetHeight() };
  map.fitBounds(bounds, { padding, maxZoom: 9, duration: duration(800) });
}

// Selects a county as a click on it would (used by search and "Use my location"), bringing it on screen if it is not.
// The keyboard focus goes to the story card's "All of Missouri" link, at the top of the county's story, so keyboard
// and screen reader users land on what changed. options.returnFocus: where the focus goes back when the county is
// left from that link (Esc), the search or "Use my location" button.
export function selectCounty(fips, options = {}) {
  const feature = countyFeature(fips);
  if (!feature) {
    return;
  }
  bringIntoView(countyItem(feature).bounds, false);
  ringSite(null);
  closePopup();
  setState({ fips });
  if (backLink) {
    backLink.focus();
    backLinkReturn = options.returnFocus || null;
  }
}

// Opens a streamgage's or well's pop-up as a click on it would (used by search). kind: 'gage' or 'well'.
// options.patch: a topic and view to switch to at the same time (the site's own view), options.returnFocus as above.
export function selectSite(feature, kind, options = {}) {
  const [x, y] = feature.geometry.coordinates;
  const county = countyFeature(feature.properties.fips);
  const item = siteItem(feature, kind);
  const dock = bringIntoView([x, y, x, y], true);
  openPopup([item, county && countyItem(county)], { focus: true, returnFocus: options.returnFocus, dock });
  ringSite(item.lngLat);
  setState({ ...(options.patch || {}), ...(county ? { fips: feature.properties.fips } : {}) });
}

// Opens a place the dock's chart stands for (map-link.js) as a click on the map would: a county is selected (a second
// click returns to statewide), a streamgage, well or point of the view on screen opens its pop-up.
export async function openPlace(place) {
  const [kind, id] = Object.entries(place)[0];
  if (kind === 'fips') {
    ringSite(null);
    closePopup();
    setState({ fips: id === state.fips ? meta.statewide_fips : id });
  } else if (kind === 'point') {
    const feature = pointFeature(state.view, id);
    if (feature) {
      selectPoint(feature, state.view);
    }
  } else {
    const file = await loadJSON(kind === 'gage' ? 'gages.geojson' : 'wells.geojson').catch(() => null);
    const feature = file && file.features.find((f) => f.properties.site_no === id);
    if (feature) {
      selectSite(feature, kind);
    }
  }
}

// Opens a point's pop-up as a click on it would. options: as for selectSite.
export function selectPoint(feature, view, options = {}) {
  const [x, y] = feature.geometry.coordinates;
  const item = pointItem({ layer: { id: `view-${view}` }, properties: feature.properties, geometry: feature.geometry });
  const county = isMissing(feature.properties.fips) ? null : countyFeature(String(feature.properties.fips));
  const dock = bringIntoView([x, y, x, y], Boolean(item.wide));
  openPopup([item, county && countyItem(county)], { focus: true, returnFocus: options.returnFocus, dock });
  ringSite(item.lngLat, item.ringRadius);
  setState({ ...(options.patch || {}), ...(county ? { fips: county.properties.fips } : {}) });
}

// A pop-up page that a feature module asks for (features.js, ctx.popup.open): { title, content (an element or text),
// cards (card descriptions, see features/README.md), lngLat (optional: the place it is about, ringed on the map and
// kept clear of the pop-up) }. Like every other pop-up it never moves the map.
// (On a narrow map, the place moves up above the bottom sheet if the sheet would hide it, as after a tap.)
export function openModulePopup(page) {
  const cards = Array.isArray(page.cards) ? page.cards : [];
  const item = {
    kind: 'module',
    title: page.title || '',
    props: {},
    content: () => (page.content instanceof Node ? page.content : document.createTextNode(page.content || '')),
    wide: cards.length > 0,
    mount: (body) => {
      const group = new CardGroup();
      const box = document.createElement('div');
      box.className = 'hydro feature-cards';
      body.append(box);
      addSpecCards(box, cards, group);
      return () => group.destroy();
    },
    lngLat: page.lngLat || null,
  };
  // A page about no place docks where every pop-up goes first, over the data card (a point at the map's left edge).
  const point = item.lngLat ? map.project(item.lngLat) : { x: 0, y: 0 };
  const dock = dockFor(point, item.wide);
  openPopup([item], { focus: Boolean(page.focus), returnFocus: page.returnFocus, dock });
  ringSite(item.lngLat);
  if (item.lngLat) {
    keepAboveSheet(point, item, dock);
  }
}

// The selection toolbar's "Zoom to selection" button.
export function zoomToSelection() {
  const feature = countyFeature(state.fips);
  if (feature) {
    fitCounty(countyItem(feature).bounds);
  }
}

// Pop-up actions. With a bottom sheet open, the place goes to the middle of the part of the map above the sheet.
function clearCenterOffset() {
  return [0, -sheetHeight() / 2];
}

export function zoomToItem(item) {
  if (item.lngLat) {
    map.flyTo({
      center: item.lngLat, zoom: Math.max(map.getZoom(), 10), offset: clearCenterOffset(), duration: duration(800),
    });
  } else if (item.bounds) {
    fitCounty(item.bounds);
  }
}

export function panToItem(item) {
  const center = item.lngLat
    || (item.bounds && [(item.bounds[0] + item.bounds[2]) / 2, (item.bounds[1] + item.bounds[3]) / 2]);
  if (center) {
    map.panTo(center, { offset: clearCenterOffset(), duration: duration(600) });
  }
}

// The cyan ring around the clicked or chosen site, kept while its pop-up is open (null removes it). radius: in pixels,
// for a symbol larger than a streamgage's (9 px when left out).
export function ringSite(lngLat, radius) {
  const properties = Number.isFinite(radius) ? { ring_radius: radius } : {};
  const data = lngLat
    ? { type: 'Feature', properties, geometry: { type: 'Point', coordinates: lngLat } }
    : EMPTY;
  map.getSource('site-highlight').setData(data);
}

export function setupSelection(theMap, metaData, counties, options) {
  map = theMap;
  meta = metaData;
  reducedMotion = options.reducedMotion;
  if (options.extraCards) {
    extraCards = options.extraCards;
  }
  countyByFips = new Map(counties.features.map((f) => [f.properties.fips, f]));
  setupBackLink();
  map.on('click', onMapClick);
  onStateChange((s, changed) => {
    followSelection(s, changed);
    if (changed.fips) {
      pickedHere = !isStatewide();
      keepPickedClear();
    }
  });
  followOpenMap();
  // Draw the starting selection of a shared link or a reload (the map opens at the statewide view).
  followSelection(state, { fips: !isStatewide() });
}
