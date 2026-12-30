// County selection on the map, as in the dashboard: a click on a county selects it (cyan outline and light cyan fill)
// and shows its pop-up; the right rail follows. A click on a streamgage or well shows the site's pop-up first (with its
// hydrographs) and the county's second, and selects the county. A click on a point of a "points" map view does the
// same when the point names its county (fips), and otherwise shows the point alone; points stacked on one spot are
// all in the pop-up, newest first, before the county. A click outside Missouri, the
// Clear selection button, or a second click on the selected county returns to statewide.
// The map never moves on these clicks: it stays where the user left it. The pop-up docks in the top corner away from
// the click, a cyan ring marks the clicked site while its pop-up is open, and a light white veil fades everything
// outside the selected county. Only an explicit request moves the map: the pop-up's "Zoom to" and "Pan to" buttons,
// the Zoom to selection button, and a gentle pan after a search or "Use my location" when the place is not on screen.
// On a narrow map (a phone, under 600 px wide) no side of the map is clear of the tapped point, so the pop-up is a
// bottom sheet over the lower part of the map instead (at most 45% of its height); so is it on a wider map when a
// click falls where neither side has room for even a narrow pop-up. That brings the one exception to "the map never
// moves": when the clicked point would be under the sheet, the map moves up just far enough to show it above the
// sheet (a short, gentle pan, at once with reduced motion; never a zoom). A pop-up never covers what was clicked.
import { state, setState, isStatewide, onStateChange } from './state.js';
import {
  openPopup, closePopup, popupFips, siteContent, countyContent, pointContent, sheetHeight,
} from './popup.js';
import { pointsAt, pickedKind } from './map-hover.js';
import { pointFeature } from './map-views.js';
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

// Where the pop-up docks, so that it does not cover the clicked or chosen point (in map pixels): the top corner on the
// side with room for it beside the point. A site's pop-up (wide) is 400 px and a county's 272 px, or narrower (down
// to 260 px) when that is what fits beside the point. When neither side has that much room, and on a narrow map, the
// pop-up is a bottom sheet instead (see keepAboveSheet).
// Returns { side: 'left' | 'right' | 'sheet', width (px, or null for the usual width) }.
const NARROWEST_POPUP = 260;

// The docked pop-up's distance from the map's left or right edge: the cards' margin (--gap in layout.css).
function popupEdge() {
  const gap = parseFloat(getComputedStyle(map.getContainer()).getPropertyValue('--gap'));
  return Number.isFinite(gap) ? gap : 15;
}

function dockFor(point, wide) {
  if (isNarrowMap()) {
    return { side: 'sheet', width: null };
  }
  const mapWidth = map.getContainer().clientWidth;
  const usual = Math.min(wide ? 400 : 272, mapWidth - 80);
  const least = Math.min(NARROWEST_POPUP, usual);
  const edge = popupEdge();
  const room = {
    left: point.x - edge - 20, // docked left starts at the window's card margin and ends 20 px before the point
    right: mapWidth - edge - point.x - 20, // docked right ends at the same margin on the right
  };
  const roomier = room.left >= room.right ? 'left' : 'right';
  if (room[roomier] >= usual) {
    return { side: roomier, width: null };
  }
  if (room[roomier] >= least) {
    return { side: roomier, width: Math.floor(room[roomier]) };
  }
  return { side: 'sheet', width: null };
}

// The height the bottom sheet takes (px): a pop-up with charts or cards grows to the sheet's full height as they load,
// so that height is kept clear for it from the start; a short one (a county) covers only its own height.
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
  const item = countyItem(countyFeature(fips) || hit);
  const dock = dockFor(event.point);
  openPopup([item], { returnFocus: map.getCanvas(), dock });
  setState({ fips });
  // After the selection tools have appeared on the sheet's top edge, so the sheet's height is final.
  keepAboveSheet(event.point, item, dock);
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
  if (!popupFips().includes(s.fips)) {
    closePopup();
  }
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

// Selects a county as a click on it would, with its pop-up (used by search and "Use my location").
// options.returnFocus: the button the user came from; the pop-up takes the keyboard focus and gives it back there.
export function selectCounty(fips, options = {}) {
  const feature = countyFeature(fips);
  if (!feature) {
    return;
  }
  const item = countyItem(feature);
  const dock = bringIntoView(item.bounds, false);
  ringSite(null);
  openPopup([item], { focus: true, returnFocus: options.returnFocus, dock });
  setState({ fips });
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
  const point = item.lngLat ? map.project(item.lngLat) : { x: map.getContainer().clientWidth, y: 0 };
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
  map.on('click', onMapClick);
  onStateChange(followSelection);
  // Draw the starting selection of a shared link or a reload (the map opens at the statewide view).
  followSelection(state, { fips: !isStatewide() });
}
