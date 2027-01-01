// What the pointer is over on the map: a streamgage, well or other point (a "points" map view) shows a small tooltip
// with its name and one line about it, and grows slightly; otherwise the county under the pointer gets a dark outline
// and a tooltip with its name and what the map view on screen shows there (view-words.js). A click keeps the tooltip,
// so a tap on a phone shows it too; it goes with a tap anywhere else, Esc, or a moving map. Both use feature states, so
// hovering never redraws the map's data. The cursor is a pointer over anything that can be clicked. The chart in the
// dock can point at a county or site here, and hears what the pointer is over (map-link.js). The reader's eyes are then
// on the chart, so its place gets the marks of a picked one, which catch the eye: the strong outline or the cyan ring.
import { loadJSON } from './data.js';
import { isMissing } from './text.js';
import { state, onStateChange } from './state.js';
import { countyLines } from './view-words.js';
import { tellMapHover, samePlace } from './map-link.js';
import { EMPTY } from './geo.js';

const GROW_MS = 120;

let map = null;
let tip = null;
let reducedMotion = false;
let hoveredCounty = null;
let hoveredSite = null; // { source, id }
let growFrame = 0;
let told = null;        // the place the dock's chart was last told of (map-link.js)
let byTouch = false;    // the last pointer on the map was a finger
let tipAt = null;       // what the tooltip on screen is beside: { point, bbox (of a tapped county, degrees), fips }

const SLACK = 3; // pixels around a symbol that still count, so small symbols are easy to hit by touch too

// The point layers that can be hovered and clicked: layer id -> { kind, radius(feature) in pixels, shown() }. The
// site layers are here from the start (10 pt circles, 9 pt squares, 11 pt triangles; 1 pt = 4/3 px); map-views.js adds
// the layer of each "points" view as it is loaded (kind 'point', radius from each point's size), with shown() true
// only while its view is the one on screen: a layer being drawn out of sight or fading out cannot be hovered.
const always = () => true;
const pickable = new Map([
  ['gages', { kind: 'gage', radius: () => 6.7, shown: always }],
  ['wells-level', { kind: 'well', radius: () => 6, shown: always }],
  ['wells-trend', { kind: 'well', radius: () => 7.3, shown: always }],
]);

// Tooltip text that feature modules supply in place of the usual one: owner -> fn({ kind, properties }) returning
// { title, line } (or nothing, to keep the usual text). kind: 'county', 'gage', 'well' or 'point'.
const hoverText = new Map();

// fn null removes the owner's text.
export function setHoverText(owner, fn) {
  if (fn) {
    hoverText.set(owner, fn);
  } else {
    hoverText.delete(owner);
  }
}

function customText(kind, properties) {
  for (const [owner, fn] of hoverText) {
    try {
      const text = fn({ kind, properties });
      if (text) {
        return text;
      }
    } catch (error) {
      console.warn(`The tooltip text of "${owner}" failed.`, error);
    }
  }
  return null;
}

export function addPickableLayer(layerId, kind, radius, shown = always) {
  pickable.set(layerId, { kind, radius, shown });
}

// 'gage', 'well' or 'point' for a feature found by pointsAt.
export function pickedKind(feature) {
  return pickable.get(feature.layer.id).kind;
}

// The points whose symbol is under the pointer (or within SLACK pixels of it), the one whose center is nearest first.
// In a dense cluster several symbols overlap the pointer; the nearest is the one the reader is on.
export function pointsAt(point) {
  const layers = [...pickable.keys()].filter((id) => map.getLayer(id)
    && map.getLayoutProperty(id, 'visibility') === 'visible' && pickable.get(id).shown());
  if (!layers.length) {
    return [];
  }
  const reach = 16 + SLACK;
  const box = [[point.x - reach, point.y - reach], [point.x + reach, point.y + reach]];
  return map.queryRenderedFeatures(box, { layers })
    .map((feature) => {
      const center = map.project(feature.geometry.coordinates);
      return { feature, distance: Math.hypot(center.x - point.x, center.y - point.y) };
    })
    .filter(({ feature, distance }) => distance <= pickable.get(feature.layer.id).radius(feature) + SLACK)
    .sort((a, b) => a.distance - b.distance)
    .map(({ feature }) => feature);
}

// The point's line in the tooltip, e.g. "Streamgage · Below normal for the date"; a points view gives its own.
function pointLine(feature) {
  const p = feature.properties;
  if (pickedKind(feature) === 'point') {
    return isMissing(p.hover_line) ? '' : p.hover_line;
  }
  if (feature.layer.id === 'gages') {
    const cls = isMissing(p.flow_class) ? 'Not ranked' : p.flow_class;
    return `Streamgage · ${cls === 'Not ranked' ? cls : `${cls} for the date`}`;
  }
  if (feature.layer.id === 'wells-trend') {
    const trend = isMissing(p.trend_class) ? 'Not enough data' : p.trend_class;
    return `Monitoring well · ${trend === 'Not enough data' ? trend : `${trend} over 30 days`}`;
  }
  return `Monitoring well · ${isMissing(p.level_class) ? 'Not ranked' : p.level_class}`;
}

// ------------------------------------------------------------------ hover states
function setCountyHover(fips) {
  if (hoveredCounty === fips) {
    return;
  }
  if (hoveredCounty) {
    map.setFeatureState({ source: 'counties', id: hoveredCounty }, { hover: false });
  }
  hoveredCounty = fips;
  if (fips) {
    map.setFeatureState({ source: 'counties', id: fips }, { hover: true });
  }
}

// Animates the "grow" state of one site from its current value to the target over GROW_MS.
function animateGrow(site, target) {
  cancelAnimationFrame(growFrame);
  if (reducedMotion) {
    map.setFeatureState(site, { grow: target });
    return;
  }
  const from = map.getFeatureState(site).grow || 0;
  const start = performance.now();
  const step = () => {
    // Read the clock here rather than using the frame's timestamp: that timestamp can be earlier than `start`, which
    // made the first step negative and shrank the marker for a moment before it grew.
    const t = Math.min(1, Math.max(0, (performance.now() - start) / GROW_MS));
    map.setFeatureState(site, { grow: from + (target - from) * t });
    if (t < 1) {
      growFrame = requestAnimationFrame(step);
    }
  };
  growFrame = requestAnimationFrame(step);
}

function setSiteHover(feature) {
  const next = feature ? { source: feature.source, id: feature.id } : null;
  if (hoveredSite && next && hoveredSite.source === next.source && hoveredSite.id === next.id) {
    return;
  }
  if (hoveredSite) {
    // The previous site shrinks back at once; only the newly hovered one animates.
    cancelAnimationFrame(growFrame);
    map.setFeatureState(hoveredSite, { grow: 0 });
  }
  hoveredSite = next;
  if (next) {
    animateGrow(next, 1);
  }
}

// ------------------------------------------------------------------ tooltip: where it goes
const TIP_GAP = 10;      // px between the tooltip and the pointer or the tapped county
const TIP_EDGE = 6;      // px between the tooltip and the edge of the open map
// Parts that float on the open map: the tool buttons, the phone's "Numbers" button, the forecast week slider, and the
// map's credits (on a phone they lie over the far southeast of the state).
const ON_THE_MAP = '.map-card, .numbers-btn, .dcast-week, .attribution';

// The open map between the cards and the parts that float on it, as boxes in pixels of the map.
export function openMap() {
  const size = map.getContainer();
  return {
    open: boxesOf(document.querySelectorAll('#map-open'))[0] || { left: 0, top: 0, right: size.clientWidth, bottom: size.clientHeight },
    taken: boxesOf(document.querySelectorAll(ON_THE_MAP)),
  };
}

// The boxes of elements on screen, in pixels of the map: { left, top, right, bottom }.
function boxesOf(elements) {
  const origin = map.getContainer().getBoundingClientRect();
  return [...elements].map((el) => el.getBoundingClientRect()).filter((r) => r.width && r.height)
    .map((r) => ({
      left: r.left - origin.left, top: r.top - origin.top, right: r.right - origin.left, bottom: r.bottom - origin.top,
    }));
}

function sharedArea(a, b) {
  const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return w > 0 && h > 0 ? w * h : 0;
}

const clamp = (value, low, high) => Math.max(low, Math.min(value, high));

// The box the tooltip must leave free: a few pixels around the mouse, or the whole county under a finger (which hides
// what is near it).
function anchorBox() {
  const { point, bbox } = tipAt;
  if (!bbox) {
    return { left: point.x, right: point.x, top: point.y, bottom: point.y };
  }
  const nw = map.project([bbox[0], bbox[3]]);
  const se = map.project([bbox[2], bbox[1]]);
  return { left: nw.x, right: se.x, top: nw.y, bottom: se.y };
}

// The tooltip's places in order of preference, as [left, top]: beside the mouse, up and to the right first; above, below
// or beside a tapped county, then anywhere along the edges of the open map and of the buttons on it (taken).
function placesFor(anchor, area, taken, w, h) {
  const above = anchor.top - TIP_GAP - h;
  const below = anchor.bottom + TIP_GAP;
  const right = anchor.right + TIP_GAP;
  const left = anchor.left - TIP_GAP - w;
  const midX = clamp((anchor.left + anchor.right - w) / 2, area.left, area.right - w);
  const midY = clamp((anchor.top + anchor.bottom - h) / 2, area.top, area.bottom - h);
  if (!tipAt.bbox) {
    return [[right, above], [left, above], [right, below + TIP_GAP], [left, below + TIP_GAP], [midX, above],
      [midX, below + TIP_GAP]];
  }
  const xs = [midX, left, right, area.left, area.right - w, ...taken.flatMap((t) => [t.left - TIP_EDGE - w, t.right + TIP_EDGE])];
  const ys = [above, below, midY, area.top, area.bottom - h, ...taken.flatMap((t) => [t.top - TIP_EDGE - h, t.bottom + TIP_EDGE])];
  return [[midX, above], [midX, below], [left, midY], [right, midY], ...xs.flatMap((x) => ys.map((y) => [x, y]))];
}

// How far a box is from another, in px (0 when they touch).
function distance(a, b) {
  return Math.hypot(Math.max(0, a.left - b.right, b.left - a.right), Math.max(0, a.top - b.bottom, b.top - a.bottom));
}

// Puts the tooltip in the nearest of those places that is inside the open map between the cards and clear of the buttons
// on it; when none is, in the one that sticks out or covers the least.
function placeTip() {
  const size = map.getContainer();
  const whole = { left: 0, top: 0, right: size.clientWidth, bottom: size.clientHeight };
  const anchor = anchorBox();
  const { open, taken } = openMap();
  // Outside the open map (the narrow strips beside the cards) the whole window is as good.
  const room = sharedArea(open, { ...anchor, right: anchor.right + 1, bottom: anchor.bottom + 1 }) ? open : whole;
  const area = {
    left: room.left + TIP_EDGE, top: room.top + TIP_EDGE, right: room.right - TIP_EDGE, bottom: room.bottom - TIP_EDGE,
  };
  const w = tip.offsetWidth;
  const h = tip.offsetHeight;
  let best = null;
  let least = Infinity;
  placesFor(anchor, area, taken, w, h).forEach(([x, y]) => {
    const box = { left: x, top: y, right: x + w, bottom: y + h };
    // The square px it hides or sticks out by, and for a tapped county how far off it is; the first of equals wins.
    const away = tipAt.bbox ? distance(box, anchor) : 0;
    const cost = 100 * ((w * h - sharedArea(box, area)) + taken.reduce((sum, t) => sum + sharedArea(box, t), 0)
      + 2 * sharedArea(box, anchor)) + away;
    if (cost < least - 1) {
      least = cost;
      best = [x, y];
    }
  });
  tip.style.left = `${clamp(best[0], 4, Math.max(4, whole.right - w - 4))}px`;
  tip.style.top = `${clamp(best[1], 4, Math.max(4, whole.bottom - h - 4))}px`;
}

// at: { point, bbox, fips } (see tipAt). lines: elements shown under the title.
function showTip(title, lines, at) {
  const name = document.createElement('b');
  name.textContent = title;
  tip.replaceChildren(name, ...lines);
  tip.hidden = false;
  tipAt = at;
  placeTip();
}

// The cards and the tool buttons can change size under a tooltip that stays (a click on a county adds buttons, and the
// phone's top card grows with a longer headline): find its place again.
function followRoom() {
  if (!('ResizeObserver' in window)) {
    return;
  }
  const watch = new ResizeObserver(() => {
    if (!tip.hidden) {
      placeTip();
    }
  });
  document.querySelectorAll(`#map-open, ${ON_THE_MAP}`).forEach((el) => watch.observe(el));
}

// ------------------------------------------------------------------ tooltip: what it says
// The current view's shape under a point of the map, or null (site, point and county views draw no such shapes).
function spotAt(point) {
  const layer = `view-${state.view}`;
  const shown = map.getLayer(layer) && map.getLayer(layer).type === 'fill'
    && map.getLayoutProperty(layer, 'visibility') === 'visible' && map.getSource(layer);
  const hit = shown ? map.queryRenderedFeatures(point, { layers: [layer] })[0] : null;
  return hit ? hit.properties : null;
}

// The hovered county, site or point as the dock's charts name it.
function placeUnder(site, county) {
  if (!site) {
    return county ? { fips: county.properties.fips } : null;
  }
  const kind = pickedKind(site);
  return { [kind]: String(kind === 'point' ? site.properties.id : site.properties.site_no) };
}

function tellPlace(place) {
  if (!samePlace(place, told)) {
    told = place;
    tellMapHover(place);
  }
}

function onMove(event) {
  const site = pointsAt(event.point)[0];
  const county = site ? null : map.queryRenderedFeatures(event.point, { layers: ['counties-fill'] })[0];
  map.getCanvas().style.cursor = site || county ? 'pointer' : '';
  setSiteHover(site || null);
  setCountyHover(county ? county.properties.fips : null);
  tellPlace(placeUnder(site, county));
  if (!site && !county) {
    tip.hidden = true;
    return;
  }
  const { properties } = site || county;
  const at = { point: event.point, bbox: county && byTouch ? bboxOf(properties) : null, fips: county ? properties.fips : null };
  const custom = customText(site ? pickedKind(site) : 'county', properties);
  if (custom) {
    const line = document.createElement('div');
    line.textContent = custom.line || '';
    line.hidden = !custom.line;
    showTip(custom.title || '', [line], at);
  } else if (site) {
    const line = document.createElement('div');
    line.textContent = pointLine(site);
    showTip(properties.site_name || properties.name || '', [line], at);
  } else {
    showTip(properties.county_name || '', countyLines(properties, spotAt(event.point)), at);
  }
}

// A county's bounding box [west, south, east, north]; a feature found on the map has its list turned into text.
function bboxOf({ bbox }) {
  const box = typeof bbox === 'string' ? JSON.parse(bbox) : bbox;
  return Array.isArray(box) && box.length === 4 ? box : null;
}

// Clears the tooltip, the hover states and the pointer cursor.
function clearHover() {
  tip.hidden = true;
  map.getCanvas().style.cursor = '';
  setCountyHover(null);
  setSiteHover(null);
  tellPlace(null);
}

// ------------------------------------------------------------------ the place the dock's chart points at
// Kind of site -> its map source and the property that holds its id (map-setup.js; map-views.js for a points view).
const siteSource = (kind) => ({ gage: ['gages', 'site_no'], well: ['wells', 'site_no'], point: [`view-${state.view}`, 'id'] }[kind]);
const RING = 12;         // px around a streamgage's symbol: wider than a picked one's ring (map-select.js), easier to find
let countyShapes = new Map();   // fips -> the county's feature (counties.geojson)

// The marks, over everything else on the map: what map-setup.js draws for a picked county and site. They have a source of
// their own with that one place in it, so the map draws nothing more while the chart points at nothing.
function addPointedLayers() {
  map.addSource('pointed', { type: 'geojson', data: EMPTY });
  const outline = (id, color, width) => map.addLayer({
    id, type: 'line', source: 'pointed', layout: { 'line-join': 'round' }, paint: { 'line-color': color, 'line-width': width },
  });
  outline('pointed-halo', '#FFFFFF', 5);
  outline('pointed-line', '#1E3A62', 3);
  map.addLayer({
    id: 'pointed-site',
    type: 'circle',
    source: 'pointed',
    filter: ['==', ['geometry-type'], 'Point'],
    paint: {
      'circle-radius': ['get', 'ring'],
      'circle-color': 'rgba(0, 255, 255, 0.25)',
      'circle-stroke-color': '#00FFFF',
      'circle-stroke-width': 3,
    },
  });
  loadJSON('counties.geojson').then((file) => {
    countyShapes = new Map(file.features.map((f) => [f.properties.fips, f]));
  }).catch(() => null);
}

// The ring around a streamgage, well or point, a little outside its symbol; nothing when it is not on the map now.
function ringAround(source, key, id) {
  const site = map.querySourceFeatures(source, { filter: ['==', ['get', key], id] })[0];
  const size = site && site.properties.symbol_radius;
  return site && { type: 'Feature', properties: { ring: size ? size + 5.3 : RING }, geometry: site.geometry };
}

// Marks the place the dock's chart points at (null: none), without the tooltip.
export function hoverPlace(place) {
  const [kind, id] = place ? Object.entries(place)[0] : [];
  const [source, key] = siteSource(kind) || [];
  const onMap = source && map.getSource(source);
  setCountyHover(kind === 'fips' ? id : null);
  setSiteHover(onMap ? { source, id } : null);
  map.getSource('pointed').setData((kind === 'fips' ? countyShapes.get(id) : onMap && ringAround(source, key, id)) || EMPTY);
}

export function setupHover(theMap, tooltip, options) {
  map = theMap;
  tip = tooltip;
  reducedMotion = options.reducedMotion;
  addPointedLayers();
  map.on('mousemove', onMove);
  // After a tap browsers may report a mouse that leaves at once; a tap's tooltip goes with the next tap (below).
  map.on('mouseout', () => {
    if (!byTouch) {
      clearHover();
    }
  });
  // The tooltip would lag behind a moving map (a drag or a zoom); it comes back with the next pointer move. When the page
  // itself moves the map to show the picked county (map-select.js), the tooltip is about that county and goes along.
  map.on('movestart', (event) => {
    if (!event.showsPicked) {
      tip.hidden = true;
    }
  });
  map.on('move', (event) => {
    if (event.showsPicked && !tip.hidden) {
      placeTip();
    }
  });
  ['pointerdown', 'pointermove'].forEach((type) => map.getCanvasContainer().addEventListener(type, (event) => {
    byTouch = event.pointerType === 'touch';
  }, true));
  // A click on a county keeps its tooltip (a tap shows it: a finger does not hover). A click on a site opens a pop-up
  // that says the same, so its tooltip goes.
  map.on('click', (event) => {
    onMove(event);
    if (pointsAt(event.point).length) {
      tip.hidden = true;
    }
  });
  // A finger never leaves the map as a mouse does, so a tap anywhere else takes away what its last tap showed.
  document.addEventListener('pointerdown', (event) => {
    if (byTouch && !map.getCanvasContainer().contains(event.target)) {
      clearHover();
    }
  }, true);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      tip.hidden = true;
    }
  }, true);
  // Another view: what the tooltip says is about the old one. Another place, after a tap: the tapped county is no
  // longer the one the page is about (a second tap on it returned to statewide).
  onStateChange((s, changed) => {
    if (changed.view || (byTouch && changed.fips && tipAt && tipAt.fips !== s.fips)) {
      tip.hidden = true;
    }
  });
  followRoom();
}
