// Links the bottom chart and the map. A chart's bar or dot can stand for a place on the map: pointing at it lights the
// place up on the map, clicking it does what a click on the map would do, and pointing at the map lights the place up
// in the chart. A place is one of { fips } (a county), { gage: site_no }, { well: site_no } or { point: id } (a point of
// the "points" map view on screen).
// The map's own functions are handed in by main.js once the map is ready; without a map these calls do nothing.
let handlers = null;
const listeners = [];

export function connectMap(mapHandlers) {
  handlers = mapHandlers;   // { point(place or null), open(place) }
}

// The chart's bar or dot under the pointer (null when none).
export function pointAtMap(place) {
  if (handlers) {
    handlers.point(place);
  }
}

export function openOnMap(place) {
  if (handlers && place) {
    handlers.open(place);
  }
}

// The county, site or point under the pointer on the map (null when none), told by map-hover.js.
export function tellMapHover(place) {
  listeners.forEach((listener) => listener(place));
}

export function onMapHover(listener) {
  listeners.push(listener);
}

export function samePlace(a, b) {
  const key = (p) => (p ? Object.entries(p).map(([k, v]) => `${k}:${v}`).join() : '');
  return key(a) === key(b);
}
