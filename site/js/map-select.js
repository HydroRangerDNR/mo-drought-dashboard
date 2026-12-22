// County selection on the map, as in the dashboard: a click on a county selects it (cyan outline and light cyan fill)
// and shows its pop-up; the right rail follows. A click on a streamgage or well shows the site's pop-up first and the
// county's second, and selects the county. A click outside Missouri, the Clear selection button, or a second click on
// the selected county returns to statewide.
// Added here: the map flies to the selected county and softly fades everything outside it, and a tooltip names the
// county under the pointer.
import { state, setState, isStatewide, onStateChange } from './state.js';
import {
  openPopup, closePopup, popupFips, popupRect, siteContent, countyContent, categoryLine,
} from './popup.js';
import { homeCamera } from './map-setup.js';
import { maskAround, boundsOf, EMPTY } from './geo.js';

const SITE_LAYERS = ['gages', 'wells-level', 'wells-trend'];
const MASK_OPACITY = 0.35;

let map = null;
let meta = null;
let countyByFips = new Map();
let reducedMotion = false;
let tip = null;
let maskTimer = null;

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

function siteItem(feature, layerId) {
  const props = feature.properties;
  return {
    kind: layerId === 'gages' ? 'gage' : 'well',
    title: props.site_name || '',
    props,
    content: () => siteContent(props, layerId === 'gages' ? 'gage' : 'well'),
    lngLat: feature.geometry.coordinates,
  };
}

// The original county feature (full geometry, not the tile-clipped copy that queryRenderedFeatures returns).
function countyFeature(fips) {
  return countyByFips.get(fips) || null;
}

function visibleSiteLayers() {
  return SITE_LAYERS.filter((id) => map.getLayoutProperty(id, 'visibility') === 'visible');
}

// Streamgages and wells under a point, with a few pixels to spare so the small symbols are easy to hit by touch too.
function sitesAt(point) {
  const box = [[point.x - 5, point.y - 5], [point.x + 5, point.y + 5]];
  return map.queryRenderedFeatures(box, { layers: visibleSiteLayers() });
}

function onMapClick(event) {
  const sites = sitesAt(event.point);
  const hit = map.queryRenderedFeatures(event.point, { layers: ['counties-fill'] })[0];
  if (sites.length) {
    const site = sites[0];
    const fips = hit ? hit.properties.fips : site.properties.fips;
    const county = countyFeature(fips);
    openPopup([siteItem(site, site.layer.id), county && countyItem(county)], { returnFocus: map.getCanvas() });
    if (county) {
      setState({ fips });
    }
    return;
  }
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
  openPopup([countyItem(countyFeature(fips) || hit)], { returnFocus: map.getCanvas() });
  setState({ fips });
}

// ------------------------------------------------------------------ hover tooltip
function showTip(event) {
  const sites = sitesAt(event.point);
  const county = map.queryRenderedFeatures(event.point, { layers: ['counties-fill'] })[0];
  map.getCanvas().style.cursor = sites.length || county ? 'pointer' : '';
  if (!county) {
    tip.hidden = true;
    return;
  }
  const name = document.createElement('b');
  name.textContent = county.properties.county_name || '';
  tip.replaceChildren(name, categoryLine(county.properties));
  tip.hidden = false;
  // Keep the tooltip inside the map: flip it to the left of the pointer near the right edge.
  const { width } = map.getContainer().getBoundingClientRect();
  const left = event.point.x + 14 + tip.offsetWidth > width ? event.point.x - 14 - tip.offsetWidth : event.point.x + 14;
  tip.style.left = `${left}px`;
  tip.style.top = `${Math.max(4, event.point.y - tip.offsetHeight - 10)}px`;
}

function hideTip() {
  tip.hidden = true;
  map.getCanvas().style.cursor = '';
}

// ------------------------------------------------------------------ highlight, mask and camera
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
    maskTimer = setTimeout(() => source.setData(EMPTY), reducedMotion ? 0 : 450);
  }
}

// Room for the docked pop-up on the left when the map is wide enough, so the county is not hidden under it.
// Room around the county when the map zooms to it. The docked pop-up covers the top left of the map, so the county is
// fitted beside it when the map is wide enough, and below it on narrow screens (phones), never under it.
function cameraPadding() {
  const mapBox = map.getContainer().getBoundingClientRect();
  const side = Math.min(60, mapBox.width / 10);
  const padding = { top: side, bottom: side + 20, right: side, left: side };
  const popup = popupRect();
  if (popup) {
    const right = popup.right - mapBox.left + 15;
    const below = popup.bottom - mapBox.top + 15;
    if (mapBox.width - right - padding.right >= 260) {
      padding.left = right;
    } else {
      // Keep at least 120 px of map for the county.
      padding.top = Math.max(side, Math.min(below, mapBox.height - padding.bottom - 120));
    }
  }
  return padding;
}

export function flyToCounty(feature, animate = true) {
  const bounds = feature.properties.bbox || boundsOf(feature.geometry);
  map.fitBounds(bounds, {
    padding: cameraPadding(),
    // Not closer than this, so the neighboring counties stay in view.
    maxZoom: 7.5,
    duration: animate && !reducedMotion ? 900 : 0,
  });
}

export function flyHome(animate = true) {
  const camera = homeCamera(map, meta.bbox);
  if (animate && !reducedMotion) {
    map.flyTo({ ...camera, duration: 900, essential: false });
  } else {
    map.jumpTo(camera);
  }
}

function followSelection(s, changed, options) {
  if (!changed.fips) {
    return;
  }
  const feature = isStatewide() ? null : countyFeature(s.fips);
  setHighlight(feature ? s.fips : null);
  setMask(feature);
  if (!popupFips().includes(s.fips)) {
    closePopup();
  }
  const animate = !options.initial;
  if (feature) {
    flyToCounty(feature, animate);
  } else {
    flyHome(animate);
  }
}

// Selects a county as a click on it would, with its pop-up (used by search and "Use my location").
// options.returnFocus: the button the user came from; the pop-up takes the keyboard focus and gives it back there.
export function selectCounty(fips, options = {}) {
  const feature = countyFeature(fips);
  if (!feature) {
    return;
  }
  openPopup([countyItem(feature)], { focus: true, returnFocus: options.returnFocus });
  if (state.fips === fips) {
    flyToCounty(feature);
  } else {
    setState({ fips });
  }
}

export function zoomToSelection() {
  const feature = countyFeature(state.fips);
  if (feature) {
    flyToCounty(feature);
  }
}

// Pop-up actions.
export function zoomToItem(item) {
  if (item.lngLat) {
    map.flyTo({ center: item.lngLat, zoom: Math.max(map.getZoom(), 10), duration: reducedMotion ? 0 : 800 });
  } else if (item.bounds) {
    map.fitBounds(item.bounds, { padding: cameraPadding(), duration: reducedMotion ? 0 : 800 });
  }
}

export function panToItem(item) {
  const center = item.lngLat
    || (item.bounds && [(item.bounds[0] + item.bounds[2]) / 2, (item.bounds[1] + item.bounds[3]) / 2]);
  if (center) {
    map.panTo(center, { duration: reducedMotion ? 0 : 600 });
  }
}

// The cyan ring on the site whose pop-up page is showing.
export function highlightSite(item) {
  const data = item && item.lngLat
    ? { type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: item.lngLat } }
    : EMPTY;
  map.getSource('site-highlight').setData(data);
}

export function setupSelection(theMap, metaData, counties, tooltip, options) {
  map = theMap;
  meta = metaData;
  tip = tooltip;
  reducedMotion = options.reducedMotion;
  countyByFips = new Map(counties.features.map((f) => [f.properties.fips, f]));
  map.on('click', onMapClick);
  map.on('mousemove', showTip);
  map.on('mouseout', hideTip);
  // The tooltip would lag behind a moving map (a drag, a zoom or a flight to a county), and after a click the pop-up
  // says the same; it comes back with the next pointer move.
  map.on('movestart', hideTip);
  map.on('click', hideTip);
  onStateChange(followSelection);
  // Draw the starting selection (a shared link or a reload) without animation.
  followSelection(state, { fips: !isStatewide() }, { initial: true });
}
