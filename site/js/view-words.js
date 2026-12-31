// What the map's hover box (map-hover.js) and the county page of a site's pop-up (map-select.js) say about a county, in
// the words of the map view on screen: the class drawn under the pointer ("110-150% of normal") with its color, the
// county's own value ("County average: 128% of normal"), and the dataset with its date. The county lines are written by
// the data pipeline (data/hover.json, tailor_view in pipeline/sections/s09d_extensions.py). Only the Drought Monitor
// view speaks of the Drought Monitor.
import { loadJSON } from './data.js';
import { state } from './state.js';
import { viewKind, viewFile } from './map-views.js';
import { categoryLine } from './popup.js';
import { isMissing } from './text.js';

let words = {};              // hover.json: view key -> { what, fips: {fips: [line, ...]} }
const classFiles = new Map(); // view key -> the file of a "counties" view (its class colors), once loaded

export function setupViewWords() {
  loadJSON('hover.json').then((file) => { words = file || {}; }).catch(() => null);
}

function swatchLine(color, text) {
  const line = document.createElement('div');
  const swatch = document.createElement('span');
  swatch.className = 'popup-swatch';
  swatch.style.background = color;
  line.append(swatch, text);
  return line;
}

function textLine(text, className) {
  const line = document.createElement('div');
  line.className = className || '';
  line.textContent = text;
  return line;
}

// The class of a "counties" view (one color per county): [color, label], or null until its file is in.
function countyClass(view, fips) {
  if (!classFiles.has(view)) {
    classFiles.set(view, null);
    loadJSON(viewFile(view)).then((file) => classFiles.set(view, file)).catch(() => classFiles.delete(view));
  }
  const file = classFiles.get(view);
  const index = file && file.fips ? file.fips[fips] : null;
  return Number.isInteger(index) ? file.classes[index] : null;
}

// The lines about a county (elements). spot: the map view's shape under the pointer (its properties), when there is one.
export function countyLines(county, spot) {
  const view = state.view;
  if (view === 'dm') {
    return [categoryLine(county), ...(isMissing(county.dm_date) ? [] : [textLine(county.dm_date, 'tip-what')])];
  }
  const said = words[view] || {};
  const lines = [];
  const cls = viewKind(view) === 'counties' ? countyClass(view, county.fips) : null;
  if (spot && !isMissing(spot.label)) {
    lines.push(swatchLine(spot.color, `${spot.label} here`));
  } else if (cls) {
    lines.push(swatchLine(cls[0], cls[1]));
  }
  ((said.fips || {})[county.fips] || []).forEach((line) => lines.push(textLine(line)));
  if (said.what) {
    lines.push(textLine(said.what, 'tip-what'));
  }
  return lines;
}
