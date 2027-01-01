// The map of the printed page (print.js): the current view's colors, points or sites, the counties, the state outline
// and the selected county, drawn as an SVG picture from the same data files the screen map reads. A picture made of
// shapes prints sharp at any size, is ready the moment the browser prints (Ctrl+P too), and needs no map tiles, so it
// prints offline as well. The screen map's background (gray canvas, rivers, highways and place names, all Esri tiles)
// is left out. County names are drawn as on the screen map: in alphabetical order, leaving out a name that would
// overlap one already placed.

const SVG = 'http://www.w3.org/2000/svg';
const NAVY = '#1E3A62';
const COUNTY_LINE = 'rgb(58, 88, 128)';
const LABEL_COLOR = 'rgb(60, 70, 86)';
const PT = 4 / 3; // 1 pt = 4/3 px; symbol sizes in the data are in points, as on the screen map
// The screen map draws view colors at layer opacity 0.85 times fill alpha 210/255; the print matches it.
const FILL_OPACITY = 0.85 * (210 / 255);
const LABEL_FONT_PX = 7 * PT;
const SITE_VIEWS = { flow: 'gages', wlvl: 'wells', wtr: 'wells' };
const TREND_SHAPES = { Rising: ['triangle-up', 11], Steady: ['circle', 9], Falling: ['triangle-down', 11] };

function svgElement(tag, attributes = {}) {
  const el = document.createElementNS(SVG, tag);
  Object.entries(attributes).forEach(([name, value]) => el.setAttribute(name, String(value)));
  return el;
}

// ------------------------------------------------------------------ projection
// Web Mercator, the screen map's projection: y of a latitude, in degrees.
function mercatorY(lat) {
  return (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
}

// A function that turns [longitude, latitude] into [x, y] pixels, fitting the box [west, south, east, north] into
// width x height (centered, with `pad` pixels around it).
function projection(bbox, width, height, pad) {
  const [west, south, east, north] = bbox;
  const top = mercatorY(north);
  const spanX = east - west;
  const spanY = top - mercatorY(south);
  const scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanY);
  const left = (width - spanX * scale) / 2;
  const upper = (height - spanY * scale) / 2;
  return ([lon, lat]) => [left + (lon - west) * scale, upper + (top - mercatorY(lat)) * scale];
}

function ringPath(ring, project) {
  const points = ring.map((position) => project(position).map((n) => n.toFixed(1)).join(' '));
  return `M${points.join('L')}Z`;
}

// SVG path data of a Polygon or MultiPolygon geometry.
function pathData(geometry, project) {
  if (!geometry) {
    return '';
  }
  let polygons = [];
  if (geometry.type === 'Polygon') {
    polygons = [geometry.coordinates];
  } else if (geometry.type === 'MultiPolygon') {
    polygons = geometry.coordinates;
  }
  return polygons.map((rings) => rings.map((ring) => ringPath(ring, project)).join('')).join('');
}

// ------------------------------------------------------------------ the layers
// A polygons view: each shape in its color, worse classes on top (as the screen map's fill-sort-key). A thin edge in
// the same color closes the hairline gaps a PDF viewer can show between touching squares of the gridded views. The
// see-through is set on the whole group, not on each shape, so the edges where two shapes meet do not print darker.
function polygonLayer(geojson, project) {
  const group = svgElement('g', { opacity: FILL_OPACITY });
  const features = [...(geojson.features || [])].sort((a, b) => (a.properties.cls || 0) - (b.properties.cls || 0));
  features.forEach((f) => {
    const color = f.properties.color;
    if (!color) {
      return;
    }
    group.append(svgElement('path', {
      d: pathData(f.geometry, project), fill: color, stroke: color, 'stroke-width': 0.5,
    }));
  });
  return group;
}

// A counties view: each county in its class color; a county with no class stays white.
function countyClassLayer(file, counties, project) {
  const group = svgElement('g', { opacity: FILL_OPACITY });
  const classes = Array.isArray(file.classes) ? file.classes : [];
  counties.features.forEach((f) => {
    const index = (file.fips || {})[f.properties.fips];
    if (Number.isInteger(index) && classes[index]) {
      group.append(svgElement('path', { d: pathData(f.geometry, project), fill: classes[index][0] }));
    }
  });
  return group;
}

// One symbol, as on the screen map: shape, fill color and size in points, with a navy 0.75 pt outline.
function symbol(shape, color, sizePt, [x, y]) {
  const r = (sizePt * PT) / 2;
  const style = { fill: color, stroke: NAVY, 'stroke-width': 0.75 * PT, 'stroke-linejoin': 'miter' };
  if (shape === 'square') {
    return svgElement('rect', { x: x - r, y: y - r, width: 2 * r, height: 2 * r, ...style });
  }
  if (shape === 'diamond') {
    return svgElement('polygon', { points: `${x},${y - r} ${x + r},${y} ${x},${y + r} ${x - r},${y}`, ...style });
  }
  if (shape === 'triangle-up' || shape === 'triangle-down') {
    // An equilateral triangle as wide as the symbol size; "down" is the same triangle turned over.
    const h = r * 2 * 0.866;
    const tip = shape === 'triangle-up' ? y - h / 2 : y + h / 2;
    const base = shape === 'triangle-up' ? y + h / 2 : y - h / 2;
    return svgElement('polygon', { points: `${x},${tip} ${x + r},${base} ${x - r},${base}`, ...style });
  }
  return svgElement('circle', { cx: x, cy: y, r, ...style });
}

function isColor(value) {
  return typeof value === 'string' && CSS.supports('color', value);
}

// A points view: each point with its own shape, color and size (defaults: a white 10 pt circle).
function pointLayer(geojson, project) {
  const group = svgElement('g');
  // Of several points on one spot the screen shows the first in the file on top (the newest report), so it is drawn last.
  [...(geojson.features || [])].reverse().forEach((f) => {
    if (!f.geometry || f.geometry.type !== 'Point') {
      return;
    }
    const p = f.properties || {};
    const size = Number.isFinite(p.size) && p.size > 0 ? p.size : 10;
    group.append(symbol(p.shape || 'circle', isColor(p.color) ? p.color : '#FFFFFF', size,
      project(f.geometry.coordinates)));
  });
  return group;
}

// The streamgages (circles by flow class) or wells (squares by level class, or triangles by 30-day trend), with the
// class colors of meta.site_classes and meta.trend_classes.
function siteLayer(view, geojson, meta, project) {
  const colors = {};
  const classes = view === 'wtr' ? meta.trend_classes : meta.site_classes;
  (classes || []).forEach((c) => {
    colors[c.label] = c.color;
  });
  const group = svgElement('g');
  (geojson.features || []).forEach((f) => {
    const p = f.properties || {};
    let shape = view === 'flow' ? 'circle' : 'square';
    let size = view === 'flow' ? 10 : 9;
    let cls = view === 'flow' ? p.flow_class : p.level_class;
    if (view === 'wtr') {
      cls = p.trend_class;
      [shape, size] = TREND_SHAPES[cls] || ['circle', 9];
    }
    group.append(symbol(shape, colors[cls] || '#FFFFFF', size, project(f.geometry.coordinates)));
  });
  return group;
}

function countyLines(counties, project) {
  const group = svgElement('g', { fill: 'none', stroke: COUNTY_LINE, 'stroke-width': 0.6 * PT });
  counties.features.forEach((f) => group.append(svgElement('path', { d: pathData(f.geometry, project) })));
  return group;
}

function stateOutline(outline, project) {
  const group = svgElement('g', { fill: 'none', stroke: NAVY, 'stroke-width': 1.3 * PT, 'stroke-linejoin': 'round' });
  (outline.features || []).forEach((f) => group.append(svgElement('path', { d: pathData(f.geometry, project) })));
  return group;
}

// The selected county as on the screen: light cyan fill and cyan outline, drawn over a navy line so it shows on paper.
function selection(feature, project) {
  const d = pathData(feature.geometry, project);
  const group = svgElement('g');
  group.append(svgElement('path', { d, fill: '#00FFFF', 'fill-opacity': 0.25, stroke: NAVY, 'stroke-width': 3.5 }));
  group.append(svgElement('path', { d, fill: 'none', stroke: '#00FFFF', 'stroke-width': 2 }));
  return group;
}

// County names at the label points of the data (cx, cy), Arial 7 pt with a white halo. A name whose box would
// overlap a name already placed is left out, in alphabetical order, as on the screen map.
function countyLabels(counties, project, selectedFips) {
  const measure = document.createElement('canvas').getContext('2d');
  measure.font = `${LABEL_FONT_PX}px Arial, "Liberation Sans", Arimo, Helvetica, sans-serif`;
  const group = svgElement('g', {
    'font-family': 'Arial, "Liberation Sans", Arimo, Helvetica, sans-serif',
    'font-size': LABEL_FONT_PX,
    'text-anchor': 'middle',
    fill: LABEL_COLOR,
    stroke: 'rgba(255, 255, 255, 0.92)',
    'stroke-width': 2 * PT * 0.75,
    'stroke-linejoin': 'round',
    'paint-order': 'stroke',
  });
  const placed = [];
  const overlaps = (box) => placed.some((b) => box.x0 < b.x1 && b.x0 < box.x1 && box.y0 < b.y1 && b.y0 < box.y1);
  const labeled = counties.features
    .filter((f) => Number.isFinite(f.properties.cx) && Number.isFinite(f.properties.cy))
    .sort((a, b) => String(a.properties.county_name).localeCompare(String(b.properties.county_name)));
  // The selected county's name is placed first, so it is never the one left out.
  const selected = labeled.filter((f) => f.properties.fips === selectedFips);
  const others = labeled.filter((f) => f.properties.fips !== selectedFips);
  [...selected, ...others].forEach((f) => {
    const name = f.properties.county || '';
    const [x, y] = project([f.properties.cx, f.properties.cy]);
    const half = measure.measureText(name).width / 2;
    const box = { x0: x - half, x1: x + half, y0: y - LABEL_FONT_PX / 2, y1: y + LABEL_FONT_PX / 2 };
    if (!name || overlaps(box)) {
      return;
    }
    placed.push(box);
    const text = svgElement('text', { x: x.toFixed(1), y: (y + LABEL_FONT_PX * 0.35).toFixed(1) });
    text.textContent = name;
    group.append(text);
  });
  return group;
}

// ------------------------------------------------------------------ the picture
// parts: { meta, view, kind ('polygons' | 'counties' | 'points' | 'sites'), viewData (the view's file, or the sites'
// GeoJSON for a site view; null when it could not be loaded), counties, outline, selectedFips, width, height }.
// Returns the <svg> element.
export function mapPicture(parts) {
  const { meta, view, kind, viewData, counties, outline, selectedFips, width, height } = parts;
  const project = projection(meta.bbox, width, height, 12);
  const svg = svgElement('svg', {
    xmlns: SVG, viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', class: 'pr-map-svg',
  });
  const clip = svgElement('clipPath', { id: 'pr-map-clip' });
  clip.append(svgElement('rect', { x: 0, y: 0, width, height }));
  const defs = svgElement('defs');
  defs.append(clip);
  const body = svgElement('g', { 'clip-path': 'url(#pr-map-clip)' });
  svg.append(defs, body);
  body.append(svgElement('rect', { x: 0, y: 0, width, height, fill: '#FFFFFF' }));
  if (viewData && kind === 'polygons') {
    body.append(polygonLayer(viewData, project));
  } else if (viewData && kind === 'counties') {
    body.append(countyClassLayer(viewData, counties, project));
  }
  body.append(countyLines(counties, project), stateOutline(outline, project));
  const selected = counties.features.find((f) => f.properties.fips === selectedFips);
  if (selected) {
    body.append(selection(selected, project));
  }
  if (viewData && kind === 'points') {
    body.append(pointLayer(viewData, project));
  } else if (viewData && kind === 'sites') {
    body.append(siteLayer(view, viewData, meta, project));
  }
  body.append(countyLabels(counties, project, selectedFips));
  return svg;
}

// The data file a view's picture needs: its own file, or the streamgages or wells for a site view.
export function siteFile(view) {
  return SITE_VIEWS[view] ? `${SITE_VIEWS[view]}.geojson` : null;
}
