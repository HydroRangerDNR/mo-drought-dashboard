// Shows the shapes of the current map view. A new view fades in while the old one fades out (200 ms). Streamgages
// show only in view "flow", well-level squares only in "wlvl" and well-trend symbols only in "wtr", as in the dashboard.
// Speed: after the page has drawn, the other views' files (views/<key>.geojson) and the site files are loaded in idle
// moments, and each view's layer is added and drawn once out of sight, so switching views later shows the shapes at
// once. A layer, once added, stays on the map (hidden), so going back to a view is instant too.
import { loadView, loadJSON } from './data.js';

// Layer opacity 0.85 times fill alpha 210/255, as in the web map.
const FILL_OPACITY = 0.85 * (210 / 255);
const SITE_VIEWS = { flow: 'gages', wlvl: 'wells-level', wtr: 'wells-trend' };

let map = null;
let shownView = null;
let fadeMs = 200;
let hideTimers = {};
const loadedSiteSources = new Set();

function layerId(key) {
  return `view-${key}`;
}

// True when every shape is a plain rectangle (the gridded views: soil moisture, rain, outlooks, ...).
function isGrid(geojson) {
  const rings = (f) => (f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : f.geometry.coordinates);
  return geojson.features.length > 0 && geojson.features.every((f) => {
    const r = rings(f);
    return r.length === 1 && r[0].length === 5;
  });
}

function addViewLayer(key, geojson) {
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

function fadeIn(key) {
  clearTimeout(hideTimers[key]);
  map.setLayoutProperty(layerId(key), 'visibility', 'visible');
  map.setPaintProperty(layerId(key), 'fill-opacity', FILL_OPACITY);
}

function fadeOut(key) {
  if (!map.getLayer(layerId(key))) {
    return;
  }
  map.setPaintProperty(layerId(key), 'fill-opacity', 0);
  hideTimers[key] = setTimeout(() => map.setLayoutProperty(layerId(key), 'visibility', 'none'), fadeMs + 50);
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

export function isSiteView(key) {
  return Boolean(SITE_VIEWS[key]);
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
// view and the panels still work). Never moves the map.
export async function showView(key) {
  const previous = shownView;
  shownView = key;
  showSites(key);
  if (previous && previous !== key) {
    fadeOut(previous);
  }
  if (SITE_VIEWS[key]) {
    return;
  }
  if (!map.getLayer(layerId(key))) {
    let geojson;
    try {
      geojson = await loadView(key);
    } catch (error) {
      console.warn(`Could not load the shapes of map view ${key}.`, error);
      return;
    }
    // A second request for the same view may have added the layer while this one waited.
    if (!map.getLayer(layerId(key))) {
      addViewLayer(key, geojson);
    }
  }
  if (shownView === key) {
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
  return new Promise((resolve) => {
    map.setLayoutProperty(layerId(key), 'visibility', 'visible');
    map.once('idle', () => {
      if (shownView !== key) {
        map.setLayoutProperty(layerId(key), 'visibility', 'none');
      }
      resolve();
    });
  });
}

// keys: the polygon views to get ready, most likely next first.
export async function preloadViews(keys) {
  await idle();
  await Promise.all(Object.keys(siteFiles).map((file) => loadJSON(siteFiles[file]).catch(() => null)));
  for (const key of keys) {
    await idle();
    if (!map.getLayer(layerId(key))) {
      let geojson;
      try {
        geojson = await loadView(key);
      } catch (error) {
        continue; // tried again, with a message, if the reader picks the view
      }
      if (map.getLayer(layerId(key))) {
        continue;
      }
      addViewLayer(key, geojson);
    }
    if (shownView !== key && map.getLayoutProperty(layerId(key), 'visibility') === 'none') {
      await warmUp(key);
    }
  }
}

// Hides or shows the current view's shapes without changing the view (the playback draws its own county colors).
export function setViewShapesHidden(hidden) {
  if (shownView && map.getLayer(layerId(shownView))) {
    map.setPaintProperty(layerId(shownView), 'fill-opacity', hidden ? 0 : FILL_OPACITY);
  }
}

export function setupViews(theMap, reducedMotion) {
  map = theMap;
  fadeMs = reducedMotion ? 0 : 200;
  hideTimers = {};
}
