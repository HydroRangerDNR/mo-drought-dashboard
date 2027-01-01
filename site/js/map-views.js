// Shows the shapes of the current map view. A new view fades in while the old one fades out (200 ms). Never moves the
// map. Four kinds of view (meta.view_info says which; a view not listed there is "polygons", or one of the three site
// views):
//   polygons  views/<key>.geojson: shapes filled with each feature's `color`.
//   counties  views/<key>.json: {"classes": [[color, label], ...], "fips": {fips: class index or null}}; each county is
//             filled with its class color (no fill for null).
//   points    views/<key>.geojson: points drawn like the streamgages (see map-symbols.js pointStyle), hoverable and
//             clickable (map-hover.js, map-select.js).
//   sites     the streamgages ("flow"), well-level squares ("wlvl") and well-trend symbols ("wtr").
// Speed: after the page has drawn, the other views' files are loaded in idle moments, and each view's layer is added
// and drawn once out of sight, so switching views later shows the shapes at once. A layer, once added, stays on the map
// (hidden), so going back to a view is instant too.
import { loadJSON } from './data.js';
import { addPickableLayer } from './map-hover.js';
import { addPointImages, pointStyle } from './map-symbols.js';

// Layer opacity 0.85 times fill alpha 210/255, as in the web map.
const FILL_OPACITY = 0.85 * (210 / 255);
const SITE_VIEWS = { flow: 'gages', wlvl: 'wells-level', wtr: 'wells-trend' };
// Views whose shapes run past Missouri (the Drought Monitor's areas are drawn for the whole region): the map covers
// everything outside the state while one of them shows (layer "outside-missouri", map-setup.js). The other views'
// files hold Missouri's cells only, so they keep the base map around the state.
const CLIPPED_VIEWS = new Set(['dm']);

let map = null;
let viewInfo = {};
let shownView = null;
let fadeMs = 200;
let hideTimers = {};
const loadedSiteSources = new Set();
const drawnViews = new Set(); // views drawn at least once (shown, or warmed up out of sight): no need to warm them up
const pointsByView = new Map(); // view key -> Map(point id -> original GeoJSON feature)
const pendingColors = new Map(); // view key -> {point id: color}, for a points view not loaded yet

function layerId(key) {
  return `view-${key}`;
}

// 'polygons', 'counties', 'points' or 'sites'.
export function viewKind(key) {
  if (SITE_VIEWS[key]) {
    return 'sites';
  }
  return (viewInfo[key] && viewInfo[key].kind) || 'polygons';
}

export function isSiteView(key) {
  return viewKind(key) === 'sites';
}

// The data file of a view. (Exported for the printed page, features/print.js, which draws the view from it.)
export function viewFile(key) {
  const info = viewInfo[key] || {};
  return info.file || `views/${key}.${info.kind === 'counties' ? 'json' : 'geojson'}`;
}

// The point feature of a points view by its id, as written in the file (a feature found on the map has its lists
// turned into text).
export function pointFeature(key, id) {
  const points = pointsByView.get(key);
  return (points && points.get(String(id))) || null;
}

// Recolors points of a points view without loading its file again (a feature module's week slider, for example).
// colors: {point id: CSS color}; points not named keep their color. A view not loaded yet gets the colors when it is.
export function setPointColors(key, colors) {
  const points = pointsByView.get(key);
  if (!points) {
    pendingColors.set(key, { ...(pendingColors.get(key) || {}), ...colors });
    return;
  }
  Object.entries(colors).forEach(([id, color]) => {
    const feature = points.get(String(id));
    if (feature) {
      feature.properties.color = color;
      styleOf(feature);
    }
  });
  const features = [...points.values()];
  addPointImages(map, features);
  map.getSource(layerId(key)).setData({ type: 'FeatureCollection', features });
}

// ------------------------------------------------------------------ adding a view's layer
// True when every shape is a plain rectangle (the gridded views: soil moisture, rain, outlooks, ...).
function isGrid(geojson) {
  const rings = (f) => (f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : f.geometry.coordinates);
  return geojson.features.length > 0 && geojson.features.every((f) => {
    const r = rings(f);
    return r.length === 1 && r[0].length === 5;
  });
}

function addPolygons(key, geojson) {
  map.addSource(layerId(key), { type: 'geojson', data: geojson });
  map.addLayer({
    id: layerId(key),
    type: 'fill',
    source: layerId(key),
    layout: {
      // Shown by fadeIn once the shapes are ready.
      visibility: 'none',
      // Higher classes draw on top, so where Drought Monitor areas overlap the worse category shows.
      'fill-sort-key': ['get', 'cls'],
    },
    paint: {
      'fill-color': ['get', 'color'],
      'fill-opacity': 0,
      'fill-opacity-transition': { duration: fadeMs },
      // Gridded views are made of touching squares; smoothing their edges would draw hairline seams between them.
      'fill-antialias': !isGrid(geojson),
    },
  }, 'playback');
}

// A counties view colors the map's own county shapes: one color per county, looked up by FIPS code.
function addCounties(key, file) {
  const classes = Array.isArray(file.classes) ? file.classes : [];
  const pairs = Object.entries(file.fips || {})
    .filter(([, index]) => Number.isInteger(index) && classes[index])
    .flatMap(([fips, index]) => [fips, classes[index][0]]);
  map.addLayer({
    id: layerId(key),
    type: 'fill',
    source: 'counties',
    layout: { visibility: 'none' },
    filter: ['in', ['get', 'fips'], ['literal', pairs.filter((v, i) => i % 2 === 0)]],
    paint: {
      'fill-color': pairs.length ? ['match', ['get', 'fips'], ...pairs, 'rgba(0, 0, 0, 0)'] : 'rgba(0, 0, 0, 0)',
      'fill-opacity': 0,
      'fill-opacity-transition': { duration: fadeMs },
    },
  }, 'playback');
}

// The symbol image and click radius of each point, from its shape, color and size.
function styleOf(feature) {
  const style = pointStyle(feature.properties);
  feature.properties.symbol_image = style.image;
  feature.properties.symbol_radius = style.radius;
}

// A points view: symbols like the streamgages, a slightly larger copy for the hovered one, and a click target.
function addPoints(key, geojson) {
  const features = (geojson.features || []).filter((f) => f.geometry && f.geometry.type === 'Point');
  features.forEach((f, i) => {
    f.properties = f.properties || {};
    if (f.properties.id === undefined || f.properties.id === null) {
      f.properties.id = `${key}-${i}`;
    }
    const recolor = (pendingColors.get(key) || {})[f.properties.id];
    if (recolor) {
      f.properties.color = recolor;
    }
    styleOf(f);
  });
  pendingColors.delete(key);
  pointsByView.set(key, new Map(features.map((f) => [String(f.properties.id), f])));
  addPointImages(map, features);
  map.addSource(layerId(key), { type: 'geojson', data: { type: 'FeatureCollection', features }, promoteId: 'id' });
  const layout = {
    visibility: 'none',
    'icon-image': ['get', 'symbol_image'],
    'icon-allow-overlap': true,
    'icon-ignore-placement': true,
  };
  map.addLayer({
    id: layerId(key),
    type: 'symbol',
    source: layerId(key),
    layout,
    paint: { 'icon-opacity': 0, 'icon-opacity-transition': { duration: fadeMs } },
  }, 'county-labels');
  map.addLayer({
    id: `${layerId(key)}-hover`,
    type: 'symbol',
    source: layerId(key),
    layout: { ...layout, 'icon-size': 1.3 },
    paint: { 'icon-opacity': ['coalesce', ['feature-state', 'grow'], 0] },
  }, 'site-highlight');
  const radius = (feature) => feature.properties.symbol_radius || 6.7;
  addPickableLayer(layerId(key), 'point', radius, () => shownView === key);
}

function addViewLayer(key, file) {
  const kind = viewKind(key);
  if (kind === 'counties') {
    addCounties(key, file);
  } else if (kind === 'points') {
    addPoints(key, file);
  } else {
    addPolygons(key, file);
  }
}

// Loads a view's file and adds its layer, once. Resolves to true when the layer is on the map.
async function ensureView(key) {
  if (map.getLayer(layerId(key))) {
    return true;
  }
  let file;
  try {
    file = await loadJSON(viewFile(key));
  } catch (error) {
    console.warn(`Could not load the shapes of map view ${key}.`, error);
    return false;
  }
  // A second request for the same view may have added the layer while this one waited.
  if (!map.getLayer(layerId(key))) {
    addViewLayer(key, file);
  }
  return true;
}

// ------------------------------------------------------------------ showing and hiding
function opacityProperty(key) {
  return viewKind(key) === 'points' ? 'icon-opacity' : 'fill-opacity';
}

function setVisibility(key, visibility) {
  map.setLayoutProperty(layerId(key), 'visibility', visibility);
  if (map.getLayer(`${layerId(key)}-hover`)) {
    map.setLayoutProperty(`${layerId(key)}-hover`, 'visibility', visibility);
  }
}

function fadeIn(key) {
  drawnViews.add(key);
  clearTimeout(hideTimers[key]);
  setVisibility(key, 'visible');
  map.setPaintProperty(layerId(key), opacityProperty(key), viewKind(key) === 'points' ? 1 : FILL_OPACITY);
}

function fadeOut(key) {
  if (!map.getLayer(layerId(key))) {
    return;
  }
  map.setPaintProperty(layerId(key), opacityProperty(key), 0);
  hideTimers[key] = setTimeout(() => setVisibility(key, 'none'), fadeMs + 50);
}

// Site layers need their GeoJSON file the first time they show.
const siteFiles = { gages: 'gages.geojson', wells: 'wells.geojson' };
async function ensureSites(sourceId) {
  if (loadedSiteSources.has(sourceId)) {
    return;
  }
  loadedSiteSources.add(sourceId);
  try {
    map.getSource(sourceId).setData(await loadJSON(siteFiles[sourceId]));
  } catch (error) {
    loadedSiteSources.delete(sourceId);
    console.warn(`Could not load ${siteFiles[sourceId]}.`, error);
  }
}

function showSites(view) {
  Object.entries(SITE_VIEWS).forEach(([key, layer]) => {
    const visibility = key === view ? 'visible' : 'none';
    map.setLayoutProperty(layer, 'visibility', visibility);
    map.setLayoutProperty(`${layer}-hover`, 'visibility', visibility);
  });
  const layer = SITE_VIEWS[view];
  if (layer) {
    ensureSites(map.getLayer(layer).source);
  }
}

// Shows one view. Resolves when its shapes are on the map (or failed to load: the legend then still explains the
// view and the panels still work).
// The cover goes on at once with a clipped view, and comes off only after that view's shapes have faded out, so they
// never show past the state line for a moment.
let coverTimer = 0;
function showOutsideCover(key) {
  if (!map.getLayer('outside-missouri')) {
    return;
  }
  clearTimeout(coverTimer);
  if (CLIPPED_VIEWS.has(key)) {
    map.setLayoutProperty('outside-missouri', 'visibility', 'visible');
    return;
  }
  coverTimer = setTimeout(() => map.setLayoutProperty('outside-missouri', 'visibility', 'none'), fadeMs + 50);
}

export async function showView(key) {
  const previous = shownView;
  shownView = key;
  showSites(key);
  showOutsideCover(key);
  if (previous && previous !== key && !SITE_VIEWS[previous]) {
    fadeOut(previous);
  }
  if (SITE_VIEWS[key]) {
    return;
  }
  if (await ensureView(key) && shownView === key) {
    fadeIn(key);
  }
}

// ------------------------------------------------------------------ loading the other views in idle moments
function idle() {
  return new Promise((resolve) => {
    if ('requestIdleCallback' in window) {
      window.requestIdleCallback(() => resolve(), { timeout: 2000 });
    } else {
      setTimeout(resolve, 200);
    }
  });
}

// Draws a hidden view once at opacity 0, so its map tiles are made now and not when the reader picks the view.
function warmUp(key) {
  drawnViews.add(key);
  return new Promise((resolve) => {
    setVisibility(key, 'visible');
    map.once('idle', () => {
      if (shownView !== key) {
        setVisibility(key, 'none');
      }
      resolve();
    });
  });
}

// Loads a view's file and adds its (hidden) layer, if that has not happened yet. Resolves to true when the layer is on
// the map; a file that cannot be loaded now is tried again, with a message, if the reader picks the view.
async function prepare(key) {
  if (map.getLayer(layerId(key))) {
    return true;
  }
  try {
    const file = await loadJSON(viewFile(key));
    if (!map.getLayer(layerId(key))) {
      addViewLayer(key, file);
    }
    return true;
  } catch (error) {
    return false;
  }
}

// keys: the views to get ready (any kind but sites), most likely next first. files: other data files the views use
// (the feature modules' data), read in the same idle moments. The bottom charts' files follow (chart-panel.js
// preloadCharts).
// Two rounds: first every file is read and every view's layer added (quick, one per idle moment, so after a few
// seconds no view needs a download); then each view is drawn once out of sight (slower, as each waits for the map
// to finish drawing), so it also shows at once.
export async function preloadViews(keys, files = []) {
  await idle();
  for (const path of [...Object.values(siteFiles), ...files]) {
    await idle();
    await loadJSON(path).catch(() => null);
  }
  const ready = [];
  for (const key of keys) {
    await idle();
    if (await prepare(key)) {
      ready.push(key);
    }
  }
  for (const key of ready) {
    if (drawnViews.has(key)) {
      continue; // already drawn when the reader looked at it
    }
    await idle();
    if (shownView !== key && map.getLayoutProperty(layerId(key), 'visibility') === 'none') {
      await warmUp(key);
    }
  }
}

// Hides or shows the current view's shapes without changing the view (the playback draws its own county colors).
export function setViewShapesHidden(hidden) {
  if (shownView && map.getLayer(layerId(shownView))) {
    const shown = viewKind(shownView) === 'points' ? 1 : FILL_OPACITY;
    map.setPaintProperty(layerId(shownView), opacityProperty(shownView), hidden ? 0 : shown);
  }
}

export function setupViews(theMap, meta, reducedMotion) {
  map = theMap;
  viewInfo = meta.view_info || {};
  fadeMs = reducedMotion ? 0 : 200;
  hideTimers = {};
}
