// What the map's hover box (map-hover.js) and the county page of a site's pop-up (map-select.js) say about a county, in
// the words of the map view on screen: the class drawn under the pointer ("110-150% of normal") with its color, the
// county's own value ("County average: 128% of normal"), and the dataset with its date. The county lines are written by
// the data pipeline (data/hover.json, tailor_view in pipeline/sections/s09d_extensions.py). Only the Drought Monitor
// view speaks of the Drought Monitor; while its look-back shows a past week, of that week.
import { loadJSON } from './data.js';
import { state, onStateChange } from './state.js';
import { viewKind, viewFile } from './map-views.js';
import { categoryLine } from './popup.js';
import { dayText, isMissing } from './text.js';

let words = {};              // hover.json: view key -> { what, fips: {fips: [line, ...]} }
const classFiles = new Map(); // view key -> the file of a "counties" view (its class colors), once loaded
let weekly = null;           // dm_weekly.json: each county's Drought Monitor category, week by week
let pastWeek = null;         // the past week the look-back shows (playback.js 'dd:week'), or null for this week

export function setupViewWords() {
  loadJSON('hover.json').then((file) => { words = file || {}; }).catch(() => null);
  loadJSON('dm_weekly.json').then((file) => { weekly = file; }).catch(() => null);
  window.addEventListener('dd:week', (event) => { pastWeek = event.detail.week; });
  // The class colors of a "counties" view are read as it opens, so the first tap on it already has them.
  const readClasses = () => {
    if (viewKind(state.view) === 'counties') {
      countyClass(state.view, null);
    }
  };
  readClasses();
  onStateChange((s, changed) => {
    if (changed.view) {
      readClasses();
    }
  });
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

// A map class in words that stand alone, since the box has no legend title beside it: the legend's "5th-10th" is "5th-10th
// percentile" here, "75-90%" is "75-90% of normal" and "2-4 in below" is "2-4 in below normal".
const CLASS_IN_FULL = {
  p30: (label) => label.replace('%', '% of normal'),
  d120: (label) => label.replace(/ (below|above)$/, ' $1 normal').replace(/^Within .+/, '$& of normal'),
};

function classWords(view, label) {
  const full = Object.hasOwn(CLASS_IN_FULL, view) ? CLASS_IN_FULL[view](String(label)) : String(label);
  return full.replace(/\d(?:st|nd|rd|th)(?![-\w])(?! percentile)/, '$& percentile');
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

// The county's worst category in the past week on the map, or null when the file has none for it.
function pastLines(county) {
  const index = weekly && weekly.weeks ? weekly.weeks.indexOf(pastWeek) : -1;
  const category = index >= 0 ? ((weekly.county_worst || {})[county.fips] || [])[index] : null;
  if (!Number.isInteger(category)) {
    return null;
  }
  const line = category < 0 ? swatchLine('#FFFFFF', 'No drought') : swatchLine(weekly.colors[category], weekly.names[category]);
  return [line, textLine(`U.S. Drought Monitor, ${dayText(pastWeek)}`, 'tip-what')];
}

// The lines about a county (elements). spot: the map view's shape under the pointer (its properties), when there is one.
export function countyLines(county, spot) {
  const view = state.view;
  if (view === 'dm') {
    return (pastWeek && pastLines(county)) || [categoryLine(county), ...(isMissing(county.dm_date) ? [] : [textLine(county.dm_date, 'tip-what')])];
  }
  const said = words[view] || {};
  const lines = [];
  const cls = viewKind(view) === 'counties' ? countyClass(view, county.fips) : null;
  if (spot && !isMissing(spot.label)) {
    lines.push(swatchLine(spot.color, classWords(view, spot.label).replace(/ \(|$/, ' here$&')));   // "90-110% of normal here (near normal)"
  } else if (cls) {
    lines.push(swatchLine(cls[0], classWords(view, cls[1])));
  }
  ((said.fips || {})[county.fips] || []).forEach((line) => lines.push(textLine(line)));
  if (said.what) {
    lines.push(textLine(said.what, 'tip-what'));
  }
  return lines;
}
