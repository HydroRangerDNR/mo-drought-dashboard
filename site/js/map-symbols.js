// Draws the map symbols of the web map (streamgage circles, well squares and trend triangles, county name labels) as
// small images and hands them to the map. Sizes follow the web map definition, which gives them in points as ArcGIS
// does (1 pt = 4/3 px).
const PT = 4 / 3;
const RATIO = 2; // images are drawn at twice their size so they stay sharp on high-density screens
const NAVY = '#1E3A62';

function newCanvas(widthPx, heightPx) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.ceil(widthPx * RATIO);
  canvas.height = Math.ceil(heightPx * RATIO);
  const ctx = canvas.getContext('2d');
  ctx.scale(RATIO, RATIO);
  return { canvas, ctx };
}

function toImage(canvas) {
  const ctx = canvas.getContext('2d');
  return ctx.getImageData(0, 0, canvas.width, canvas.height);
}

// One marker: shape 'circle', 'square', 'diamond', 'up' or 'down' (triangles), fill color, size in points, navy
// 0.75 pt outline.
function markerImage(shape, color, sizePt) {
  const size = sizePt * PT;
  const line = 0.75 * PT;
  const box = size + line + 2;
  const { canvas, ctx } = newCanvas(box, box);
  const c = box / 2;
  const r = size / 2;
  ctx.beginPath();
  if (shape === 'circle') {
    ctx.arc(c, c, r, 0, Math.PI * 2);
  } else if (shape === 'square') {
    ctx.rect(c - r, c - r, size, size);
  } else if (shape === 'diamond') {
    ctx.moveTo(c, c - r);
    ctx.lineTo(c + r, c);
    ctx.lineTo(c, c + r);
    ctx.lineTo(c - r, c);
    ctx.closePath();
  } else {
    // An equilateral triangle as wide as the symbol size; 'down' is the same triangle turned 180 degrees.
    const h = size * 0.866;
    const tip = shape === 'up' ? c - h / 2 : c + h / 2;
    const base = shape === 'up' ? c + h / 2 : c - h / 2;
    ctx.moveTo(c, tip);
    ctx.lineTo(c + r, base);
    ctx.lineTo(c - r, base);
    ctx.closePath();
  }
  ctx.fillStyle = color;
  ctx.fill();
  ctx.lineWidth = line;
  ctx.lineJoin = 'miter';
  ctx.strokeStyle = NAVY;
  ctx.stroke();
  return toImage(canvas);
}

// A county name label: Arial 8 pt with a thin white halo, as in the web map's labeling rule. The color is the navy of
// the rule as it looks on the Esri map, where the small text is drawn lighter (darkest pixels about rgb(60, 70, 85)).
// The map leaves out a label whose image would overlap another label's image. The Esri map decides overlaps by the
// letters' own box, so the image is only as large as the letters (13 px tall, and 1 px narrower than the ink, which
// trims only the soft edge of the first and last letter); with it the opening map shows the Esri screenshot's labels.
const LABEL_COLOR = 'rgb(60, 70, 86)';

export function labelImage(text) {
  const fontPx = 8 * PT;
  const halo = 1 * PT;
  const font = `${fontPx}px Arial, "Liberation Sans", Arimo, Helvetica, sans-serif`;
  const measure = newCanvas(1, 1).ctx;
  measure.font = font;
  const metrics = measure.measureText(text);
  const width = Math.ceil((metrics.actualBoundingBoxLeft + metrics.actualBoundingBoxRight) * RATIO) / RATIO - 1;
  const height = 13;
  const { canvas, ctx } = newCanvas(width, height);
  ctx.font = font;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.lineWidth = halo * 2;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.92)';
  ctx.strokeText(text, width / 2, height / 2 + 0.5);
  ctx.fillStyle = LABEL_COLOR;
  ctx.fillText(text, width / 2, height / 2 + 0.5);
  return toImage(canvas);
}

// Registers every site symbol under a name the map layers look up: "gage:<flow class>", "wlvl:<level class>" and
// "wtr:<trend class>". Classes and colors come from meta.site_classes and meta.trend_classes.
export function addSiteImages(map, meta) {
  (meta.site_classes || []).forEach(({ color, label }) => {
    map.addImage(`gage:${label}`, markerImage('circle', color, 10), { pixelRatio: RATIO });
    map.addImage(`wlvl:${label}`, markerImage('square', color, 9), { pixelRatio: RATIO });
  });
  const trendShapes = { Rising: ['up', 11], Steady: ['circle', 9], Falling: ['down', 11] };
  (meta.trend_classes || []).forEach(({ color, label }) => {
    const [shape, size] = trendShapes[label] || ['circle', 9];
    map.addImage(`wtr:${label}`, markerImage(shape, color, size), { pixelRatio: RATIO });
  });
}

// Registers one label image per county, named "label:<fips>".
export function addLabelImages(map, counties) {
  counties.features.forEach((f) => {
    const p = f.properties;
    map.addImage(`label:${p.fips}`, labelImage(p.county || ''), { pixelRatio: RATIO });
  });
}

// ------------------------------------------------------------------ symbols of the "points" map views
// A point feature's shape, color and size (with the defaults of the data contract: a 10 pt circle).
const POINT_SHAPES = {
  circle: 'circle', square: 'square', diamond: 'diamond', 'triangle-up': 'up', 'triangle-down': 'down',
};

export function pointStyle(properties) {
  const shape = POINT_SHAPES[properties.shape] ? properties.shape : 'circle';
  // Any CSS color the browser understands ("#E60000", "rgb(230, 0, 0)"); white when it is missing or misspelled.
  const color = typeof properties.color === 'string' && CSS.supports('color', properties.color)
    ? properties.color : '#FFFFFF';
  const size = Number.isFinite(properties.size) && properties.size > 0 ? properties.size : 10;
  return { shape, color, size, image: `pt:${shape}:${color}:${size}`, radius: (size * PT) / 2 };
}

// Registers the symbol images a points view needs (each shape, color and size once).
export function addPointImages(map, features) {
  features.forEach((f) => {
    const { shape, color, size, image } = pointStyle(f.properties);
    if (!map.hasImage(image)) {
      map.addImage(image, markerImage(POINT_SHAPES[shape], color, size), { pixelRatio: RATIO });
    }
  });
}
