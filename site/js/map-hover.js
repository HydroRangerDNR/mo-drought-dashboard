// What the pointer is over on the map: a streamgage, well or other point (a "points" map view) shows a small tooltip
// with its name and one line about it, and grows slightly; otherwise the county under the pointer gets a dark outline
// and a tooltip with its name and what the map view on screen shows there (view-words.js). A click keeps the tooltip,
// so a tap on a phone shows it too. Both use feature states, so hovering never redraws the map's data. The cursor is a
// pointer over anything that can be clicked. The chart in the dock can point at a county or site here, and hears what
// the pointer is over (map-link.js).
import { isMissing } from './text.js';
import { state, onStateChange } from './state.js';
import { countyLines } from './view-words.js';
import { tellMapHover, samePlace } from './map-link.js';

const GROW_MS = 120;

let map = null;
let tip = null;
let reducedMotion = false;
let hoveredCounty = null;
let hoveredSite = null; // { source, id }
let growFrame = 0;
let told = null;        // the place the dock's chart was last told of (map-link.js)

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

// ------------------------------------------------------------------ tooltip
function placeTip(point) {
  const { width } = map.getContainer().getBoundingClientRect();
  const left = point.x + 14 + tip.offsetWidth > width ? point.x - 14 - tip.offsetWidth : point.x + 14;
  tip.style.left = `${left}px`;
  tip.style.top = `${Math.max(4, point.y - tip.offsetHeight - 10)}px`;
}

// lines: elements shown under the title.
function showTip(title, lines, point) {
  const name = document.createElement('b');
  name.textContent = title;
  tip.replaceChildren(name, ...lines);
  tip.hidden = false;
  placeTip(point);
}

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
  const custom = site || county ? customText(site ? pickedKind(site) : 'county', (site || county).properties) : null;
  if (custom) {
    const line = document.createElement('div');
    line.textContent = custom.line || '';
    line.hidden = !custom.line;
    showTip(custom.title || '', [line], event.point);
  } else if (site) {
    const line = document.createElement('div');
    line.textContent = pointLine(site);
    showTip(site.properties.site_name || site.properties.name || '', [line], event.point);
  } else if (county) {
    showTip(county.properties.county_name || '', countyLines(county.properties, spotAt(event.point)), event.point);
  } else {
    tip.hidden = true;
  }
}

// Clears the tooltip, the hover states and the pointer cursor.
function clearHover() {
  tip.hidden = true;
  map.getCanvas().style.cursor = '';
  setCountyHover(null);
  setSiteHover(null);
  tellPlace(null);
}

// Lights up the place the dock's chart points at (null: none), as the pointer on the map would, without the tooltip.
const SITE_SOURCES = { gage: 'gages', well: 'wells' };

export function hoverPlace(place) {
  const [kind, id] = place ? Object.entries(place)[0] : [];
  const source = SITE_SOURCES[kind] || (kind === 'point' ? `view-${state.view}` : null);
  setCountyHover(kind === 'fips' ? id : null);
  setSiteHover(source && map.getSource(source) ? { source, id } : null);
}

export function setupHover(theMap, tooltip, options) {
  map = theMap;
  tip = tooltip;
  reducedMotion = options.reducedMotion;
  map.on('mousemove', onMove);
  map.on('mouseout', clearHover);
  // The tooltip would lag behind a moving map (a drag or a zoom); it comes back with the next pointer move.
  map.on('movestart', () => {
    tip.hidden = true;
  });
  // A click on a county keeps its tooltip (a tap shows it: a finger does not hover). A click on a site opens a pop-up
  // that says the same, so its tooltip goes.
  map.on('click', (event) => {
    onMove(event);
    if (pointsAt(event.point).length) {
      tip.hidden = true;
    }
  });
  // Another view: what the tooltip says is about the old one.
  onStateChange((s, changed) => {
    if (changed.view) {
      tip.hidden = true;
    }
  });
}
