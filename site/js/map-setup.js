// Creates the map (MapLibre GL JS) with the layers of the dashboard's web map, bottom to top:
//   Light Gray Canvas base, the map-view shapes (added per view in map-views.js), the Drought Monitor playback, the
//   cover outside Missouri (hides shapes that run past the state line), Esri Hydro Reference Overlay (90%), World
//   Transportation (55%), the Missouri outline, the counties, the county outline of the county under the pointer, the
//   white halo of the selection outline, streamgages and wells, the county labels (drawn over the site symbols, as on
//   the Esri map), the enlarged copy of the site under the pointer, the Light Gray Reference labels, the fade mask
//   outside the selected county and the selection outline.
// The opening view is meta.bbox fitted into the part of the map the floating cards leave open (homeCamera).
import { Map as MapLibreMap, LngLatBounds } from '../vendor/maplibre-gl/maplibre-gl.mjs';
import { EMPTY, maskAround } from './geo.js';
import { addSiteImages, addLabelImages } from './map-symbols.js';

const NAVY = '#1E3A62';
const PT = 4 / 3;
// The color of the Light Gray Canvas base where it has nothing drawn (measured on its tiles), so the cover outside
// Missouri reads as plain base map.
const BASE_GRAY = '#EFEFEF';

// Esri tile services order tile numbers z/y/x.
const TILES = {
  base: 'https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
  rivers: 'https://tiles.arcgis.com/tiles/P3ePLMYs2RVChkJx/arcgis/rest/services/Esri_Hydro_Reference_Overlay/MapServer/tile/{z}/{y}/{x}',
  highways: 'https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}',
  reference: 'https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}',
};

// 256-pixel tiles: MapLibre zoom z shows tile level z + 1, the same scale as the Esri map's level z + 1.
function rasterSource(url, maxzoom) {
  return { type: 'raster', tiles: [url], tileSize: 256, maxzoom };
}

// One point per county at its label position (cx, cy from the pipeline), for the label images. "order" is the
// county's place in alphabetical order of its full name, the order in which labels claim their space on the map.
function labelPoints(counties) {
  const names = counties.features.map((f) => f.properties.county_name || '').sort();
  return {
    type: 'FeatureCollection',
    features: counties.features
      .filter((f) => Number.isFinite(f.properties.cx) && Number.isFinite(f.properties.cy))
      .map((f) => ({
        type: 'Feature',
        properties: { fips: f.properties.fips, order: names.indexOf(f.properties.county_name || '') },
        geometry: { type: 'Point', coordinates: [f.properties.cx, f.properties.cy] },
      })),
  };
}

// Mercer and Wright: their labels stand 3 px right of the county's label point, where there is free room. At the opening
// view they touch the label of the county to their left (Harrison, Webster) by a pixel, and would be left out for it.
const NUDGED_LABELS = ['29129', '29229'];

function siteLayer(id, source, imagePrefix, classField, fallbackClass) {
  return {
    id,
    type: 'symbol',
    source,
    layout: {
      visibility: 'none',
      'icon-image': ['coalesce',
        ['image', ['concat', imagePrefix, ['get', classField]]],
        ['image', `${imagePrefix}${fallbackClass}`]],
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  };
}

// A slightly larger copy of a site layer, drawn on top and invisible except for the site under the pointer: its
// "grow" feature state (0 to 1, animated in map-hover.js) fades the larger symbol in, so the marker seems to grow.
function siteHoverLayer(baseLayer) {
  return {
    ...baseLayer,
    id: `${baseLayer.id}-hover`,
    layout: { ...baseLayer.layout, 'icon-size': 1.3 },
    paint: { 'icon-opacity': ['coalesce', ['feature-state', 'grow'], 0] },
  };
}

// The world with Missouri cut out (holes in the shape of each part of the state outline); nothing when the outline
// could not be loaded, so the views are then drawn uncut rather than hidden.
function outsideOf(outline) {
  const features = (outline && outline.features) || [];
  if (!features.length) {
    return EMPTY;
  }
  const parts = features.flatMap((f) => {
    const g = f.geometry;
    if (!g) return [];
    return g.type === 'MultiPolygon' ? g.coordinates : [g.coordinates];
  });
  return maskAround({ type: 'MultiPolygon', coordinates: parts });
}

function mapStyle(counties, outline) {
  const noSelection = ['==', ['get', 'fips'], ''];
  const siteLayers = [
    siteLayer('gages', 'gages', 'gage:', 'flow_class', 'Not ranked'),
    siteLayer('wells-level', 'wells', 'wlvl:', 'level_class', 'Not ranked'),
    siteLayer('wells-trend', 'wells', 'wtr:', 'trend_class', 'Not enough data'),
  ];
  return {
    version: 8,
    sources: {
      base: rasterSource(TILES.base, 16),
      rivers: rasterSource(TILES.rivers, 16),
      highways: rasterSource(TILES.highways, 16),
      reference: rasterSource(TILES.reference, 16),
      outline: { type: 'geojson', data: outline },
      counties: { type: 'geojson', data: counties, promoteId: 'fips' },
      labels: { type: 'geojson', data: labelPoints(counties) },
      gages: { type: 'geojson', data: EMPTY, promoteId: 'site_no' },
      wells: { type: 'geojson', data: EMPTY, promoteId: 'site_no' },
      'site-highlight': { type: 'geojson', data: EMPTY },
      mask: { type: 'geojson', data: EMPTY },
      outside: { type: 'geojson', data: outsideOf(outline) },
    },
    layers: [
      { id: 'base', type: 'raster', source: 'base' },
      // Map-view shapes go here (map-views.js adds them before 'playback').
      {
        id: 'playback',
        type: 'fill',
        source: 'counties',
        layout: { visibility: 'none' },
        paint: {
          'fill-color': ['coalesce', ['feature-state', 'color'], 'rgba(0,0,0,0)'],
          'fill-opacity': 0.85 * (210 / 255),
          'fill-antialias': false,
        },
      },
      // The Drought Monitor's shapes are drawn for the whole region and run past the state line; this cover in the
      // base map's gray hides them outside Missouri (map-views.js shows it only for the views listed in CLIPPED_VIEWS).
      // It lies under the rivers, roads, outline, county lines and labels, so those still read outside the state.
      {
        id: 'outside-missouri',
        type: 'fill',
        source: 'outside',
        paint: { 'fill-color': BASE_GRAY, 'fill-opacity': 1, 'fill-antialias': false },
      },
      { id: 'rivers', type: 'raster', source: 'rivers', paint: { 'raster-opacity': 0.9 } },
      { id: 'highways', type: 'raster', source: 'highways', paint: { 'raster-opacity': 0.55 } },
      { id: 'outline', type: 'line', source: 'outline', paint: { 'line-color': NAVY, 'line-width': 1.3 * PT } },
      // Nearly clear (alpha 3/255) as in the web map: it is there to be clicked and hovered.
      { id: 'counties-fill', type: 'fill', source: 'counties', paint: { 'fill-color': '#FFFFFF', 'fill-opacity': 3 / 255 } },
      {
        id: 'counties-line',
        type: 'line',
        source: 'counties',
        paint: { 'line-color': 'rgb(58, 88, 128)', 'line-width': 0.6 * PT },
      },
      // The outline of the county under the pointer (its "hover" feature state, set in map-hover.js).
      {
        id: 'county-hover',
        type: 'line',
        source: 'counties',
        paint: {
          'line-color': NAVY,
          'line-width': 2,
          'line-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 0.8, 0],
        },
      },
      // The selected county keeps its own colors (a tint would change the hue of the view's color under it, red to
      // olive): it is marked only by a navy outline (selection-line, 3 px) over this 5 px white line, which leaves a
      // 1 px white halo on each side. The id is the old fill's, which Compare (features/compare.js) copies to its map.
      {
        id: 'selection-fill',
        type: 'line',
        source: 'counties',
        filter: noSelection,
        layout: { 'line-join': 'round' },
        paint: { 'line-color': '#FFFFFF', 'line-width': 5 },
      },
      ...siteLayers,
      {
        id: 'county-labels',
        type: 'symbol',
        source: 'labels',
        minzoom: 5.5,
        layout: {
          'icon-image': ['concat', 'label:', ['get', 'fips']],
          // A label that would overlap another label is left out, as on the Esri map; labels are placed in
          // alphabetical order of the county names, which gives the Esri screenshots' set of labels.
          'icon-allow-overlap': false,
          'icon-padding': 0,
          'icon-offset': ['match', ['get', 'fips'], NUDGED_LABELS, ['literal', [3, 0]], ['literal', [0, 0]]],
          'symbol-sort-key': ['get', 'order'],
        },
      },
      ...siteLayers.map(siteHoverLayer),
      {
        id: 'site-highlight',
        type: 'circle',
        source: 'site-highlight',
        paint: {
          // 9 px around a streamgage; map-select.js sets a larger ring for a larger symbol of a points view.
          'circle-radius': ['coalesce', ['get', 'ring_radius'], 9],
          'circle-color': 'rgba(0, 255, 255, 0.25)',
          'circle-stroke-color': '#00FFFF',
          'circle-stroke-width': 2,
        },
      },
      { id: 'reference', type: 'raster', source: 'reference' },
      {
        id: 'mask',
        type: 'fill',
        source: 'mask',
        paint: { 'fill-color': '#FFFFFF', 'fill-opacity': 0, 'fill-opacity-transition': { duration: 200 } },
      },
      {
        id: 'selection-line',
        type: 'line',
        source: 'counties',
        filter: noSelection,
        layout: { 'line-join': 'round' },
        paint: { 'line-color': NAVY, 'line-width': 3 },
      },
    ],
  };
}

// The opening view: meta.bbox (Missouri with a little room around it) fitted into the open area the floating cards
// leave (#map-open, layout.css), so the cards never cover the state when the page opens. Where that area is too small
// to use (the phone layout gives it its own place), the whole map is used.
const SMALLEST_OPEN_AREA = 120; // px, either side
const OPEN_MARGIN = 6; // px kept clear inside the open area, so the outline never touches a card

function openAreaPadding(map) {
  const open = document.getElementById('map-open');
  if (!open) {
    return 0;
  }
  const area = open.getBoundingClientRect();
  const whole = map.getContainer().getBoundingClientRect();
  if (area.width < SMALLEST_OPEN_AREA || area.height < SMALLEST_OPEN_AREA) {
    return 0;
  }
  return {
    top: Math.max(0, area.top - whole.top) + OPEN_MARGIN,
    left: Math.max(0, area.left - whole.left) + OPEN_MARGIN,
    right: Math.max(0, whole.right - area.right) + OPEN_MARGIN,
    bottom: Math.max(0, whole.bottom - area.bottom) + OPEN_MARGIN,
  };
}

function homeCamera(map, bbox) {
  const bounds = new LngLatBounds([bbox[0], bbox[1]], [bbox[2], bbox[3]]);
  const fit = map.cameraForBounds(bounds, { padding: openAreaPadding(map) });
  if (!fit) {
    return { center: bounds.getCenter(), zoom: 6 };
  }
  return { center: fit.center, zoom: fit.zoom };
}

// The camera fitHome last set: while the map is still there, it shows the opening view.
let lastHome = null;

// Fits the opening view again: when the cards around the open area changed size before the reader touched the map
// (on a phone the chart dock grows once its mode buttons are in), and for the "Whole state" button.
// duration: ms of a smooth move ("Whole state"), or none for a jump.
export function fitHome(map, bbox, duration = 0) {
  lastHome = homeCamera(map, bbox);
  if (duration) {
    map.easeTo({ ...lastHome, duration });
  } else {
    map.jumpTo(lastHome);
  }
}

// After a change of map view: the chart dock is hidden on views with a tall data card (plan, res), so the open area
// changes. If the map still shows the opening view, fit it again, so the dock never covers the south of the state; a
// map that the reader or the page has moved stays where it is.
export function refitHomeIfUnmoved(map, bbox) {
  if (!lastHome) {
    return;
  }
  const center = map.getCenter();
  const unmoved = Math.abs(map.getZoom() - lastHome.zoom) < 1e-6
    && Math.abs(center.lng - lastHome.center.lng) < 1e-6 && Math.abs(center.lat - lastHome.center.lat) < 1e-6;
  if (unmoved) {
    fitHome(map, bbox);
  }
}

// The page's data the map is built from, kept for a second map (buildMapStyle, createSecondMap).
let built = null; // { meta, counties, outline }

// The style of the page's map (basemap, overlays, counties, labels, site layers, selection), as a new object each time,
// for a second map such as a side-by-side comparison (feature modules: ctx.buildMapStyle). Map views are not in it:
// map-views.js adds them to the page's map as they are shown.
export function buildMapStyle() {
  return mapStyle(built.counties, built.outline);
}

// A second map with the page map's style and symbol images, at the page map's camera unless options say otherwise.
// options: any MapLibre map options (container is the element to draw in). Resolves when its style is ready.
export function createSecondMap(container, page, options = {}) {
  const map = new MapLibreMap({
    container,
    style: buildMapStyle(),
    center: page.getCenter(),
    zoom: page.getZoom(),
    minZoom: 3,
    maxZoom: 14,
    dragRotate: false,
    pitchWithRotate: false,
    touchPitch: false,
    attributionControl: false,
    fadeDuration: 150,
    renderWorldCopies: false,
    ...options,
  });
  map.touchZoomRotate.disableRotation();
  map.keyboard.disableRotation();
  quietTileErrors(map);
  return new Promise((resolve) => {
    map.once('style.load', () => {
      addSiteImages(map, built.meta);
      addLabelImages(map, built.counties);
      resolve(map);
    });
  });
}

// A missing basemap or overlay tile (for example where the rivers overlay has nothing to draw, or offline) is not a
// page error; anything else is reported in the browser console.
function quietTileErrors(map) {
  map.on('error', (event) => {
    if (!(event.sourceId && TILES[event.sourceId])) {
      console.error(event.error || event);
    }
  });
}

// Builds the map and resolves when its style and symbol images are ready.
export function createMap(container, meta, counties, outline) {
  built = { meta, counties, outline };
  const map = new MapLibreMap({
    container,
    style: mapStyle(counties, outline),
    bounds: meta.bbox,
    minZoom: 3,
    maxZoom: 14,
    dragRotate: false,
    pitchWithRotate: false,
    touchPitch: false,
    attributionControl: false,
    // County labels fade in and out over 150 ms as the map moves, instead of popping.
    fadeDuration: 150,
    renderWorldCopies: false,
  });
  map.touchZoomRotate.disableRotation();
  map.keyboard.disableRotation();
  quietTileErrors(map);
  map.jumpTo(homeCamera(map, meta.bbox));
  return new Promise((resolve) => {
    map.once('style.load', () => {
      addSiteImages(map, meta);
      addLabelImages(map, counties);
      resolve(map);
    });
  });
}
