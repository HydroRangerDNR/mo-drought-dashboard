// Small geometry helpers for longitude/latitude GeoJSON: which county a point falls in (for "Use my location"), the
// box around a county, and the white mask that fades everything outside the selected county.

// The polygons of a Polygon or MultiPolygon geometry as a list of ring lists.
function polygonsOf(geometry) {
  if (!geometry) return [];
  if (geometry.type === 'Polygon') return [geometry.coordinates];
  if (geometry.type === 'MultiPolygon') return geometry.coordinates;
  return [];
}

// Even-odd ray test of one ring.
function inRing(lon, lat, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i, i += 1) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) {
      inside = !inside;
    }
  }
  return inside;
}

// True when the point is inside the geometry (inside an outer ring and not inside one of its holes).
export function pointInGeometry(lon, lat, geometry) {
  return polygonsOf(geometry).some(
    (rings) => rings.length && inRing(lon, lat, rings[0]) && !rings.slice(1).some((hole) => inRing(lon, lat, hole)),
  );
}

// The county feature that contains the point, or null.
export function countyAt(counties, lon, lat) {
  return counties.features.find((f) => pointInGeometry(lon, lat, f.geometry)) || null;
}

// [west, south, east, north] of a geometry. The pipeline also writes a bbox per county; this is the fallback.
export function boundsOf(geometry) {
  let w = Infinity;
  let s = Infinity;
  let e = -Infinity;
  let n = -Infinity;
  polygonsOf(geometry).forEach((rings) => rings[0].forEach(([x, y]) => {
    w = Math.min(w, x); s = Math.min(s, y); e = Math.max(e, x); n = Math.max(n, y);
  }));
  return [w, s, e, n];
}

// A polygon covering the whole world with the county cut out of it, so a white fill on it fades everything else.
export function maskAround(geometry) {
  const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
  const holes = polygonsOf(geometry).map((rings) => rings[0].slice().reverse());
  return {
    type: 'FeatureCollection',
    features: [{ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...holes] } }],
  };
}

export const EMPTY = { type: 'FeatureCollection', features: [] };
