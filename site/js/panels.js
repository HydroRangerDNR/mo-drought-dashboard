// The text panels: the story card (headline, takeaway, legend), the data card (numbers) and the dock (the line above
// the chart and the note beside it). Their HTML is written by the data pipeline (places.json, panels.json,
// legend.json, and the optional rail_lines.json under the takeaway) and is inserted as HTML. A missing piece shows the
// dashboard's own "no data" sentence (meta.no_data), never a blank.
import { state, onStateChange } from './state.js';
import { escapeHtml, isMissing } from './text.js';
import { mergeShares } from './story-legend.js';

const TRAILING_DATE = /\s(\S+ \d{1,2}(?:, \d{4})?)$/; // "... Monitor, Dec 22" -> "Dec 22"

// The headline's first line ("Missouri · U.S. Drought Monitor, Dec 22"): its date is kept on one line, so a narrow
// card never leaves "22" alone on the next line.
function keepDateTogether(box) {
  const line = box.querySelector(':scope > div > div:first-child');
  const text = line && line.childNodes.length === 1 && line.firstChild.nodeType === Node.TEXT_NODE
    ? line.textContent : '';
  const found = TRAILING_DATE.exec(text);
  if (!found) {
    return;
  }
  const date = document.createElement('span');
  date.className = 'nowrap';
  date.textContent = found[1];
  line.replaceChildren(text.slice(0, found.index + 1), date);
}

let data = null;

function noData(key) {
  const text = (data.meta.no_data || {})[key] || '';
  return `<div class="no-data">${escapeHtml(text)}</div>`;
}

function htmlOr(value, noDataKey) {
  return isMissing(value) ? noData(noDataKey) : value;
}

function drawHero(place) {
  const hero = document.getElementById('hero');
  const box = document.createElement('div');
  box.className = 'hero-box';
  if (place && !isMissing(place.hero_html)) {
    box.style.background = place.hero_bg || '#E3EAF2';
    box.style.color = place.hero_fg || '';
    // The story card shows the class color as a bar beside the headline instead of a filled box (layout.css).
    box.style.setProperty('--hero-color', place.hero_bg || '#E3EAF2');
    box.innerHTML = place.hero_html;
    keepDateTogether(box);
  } else {
    box.style.background = '#E3EAF2';
    box.innerHTML = noData('hero');
  }
  hero.replaceChildren(box);
}

// The place's extra lines (rail_lines.json), under a thin rule; nothing when the place has none.
function railLinesHtml() {
  const lines = (data.railLines || {})[state.fips];
  if (!Array.isArray(lines)) {
    return '';
  }
  const shown = lines.filter((line) => !isMissing(line));
  return shown.length ? `<div class="rail-lines">${shown.map((line) => `<div>${line}</div>`).join('')}</div>` : '';
}

// The then-and-now labels under the takeaway's four numbers ("12 weeks ago") read "12 wks ago" in the narrow story
// card, so each stays on one line; the full words show as a tooltip.
function shortenWeeks(take) {
  take.querySelectorAll('span').forEach((span) => {
    const found = /^(\d+) weeks ago$/.exec(span.textContent.trim());
    if (found && span.children.length === 0) {
      span.title = span.textContent.trim();
      span.textContent = `${found[1]} wks ago`;
    }
  });
}

function drawPlace() {
  const place = data.places[state.fips];
  drawHero(place);
  const take = document.getElementById('take');
  const lines = railLinesHtml();
  take.innerHTML = htmlOr(place && place.take_html, 'take') + lines;
  shortenWeeks(take);
  take.classList.toggle('has-lines', Boolean(lines));
}

// A view whose numbers are long (meta.view_info[view].rail = "tall") gives its numbers panel the space of the chart
// line, chart and chart note, which are hidden for that view and come back on leaving it (layout.css .rail-tall).
function setRailHeight() {
  const info = (data.meta.view_info || {})[state.view] || {};
  document.querySelector('.rail').classList.toggle('rail-tall', info.rail === 'tall');
}

// The Drought Monitor chart's line from the pipeline ("Share of Howell County in each Drought Monitor category, weekly,
// last 12 months") is too long for the dock beside the look-back; it is shortened here, keeping the place's name
// ("Share of Howell County by Drought Monitor category, past 12 months"; the bars and the tooltip's "Week of" say it is
// weekly). Other lines are kept as written.
function shortChartTitle(html) {
  return html.replace(' in each Drought Monitor category, weekly, last 12 months',
    ' by Drought Monitor category, past 12 months');
}

function drawView() {
  setRailHeight();
  const panel = ((data.panels[state.fips] || {})[state.view]) || {};
  document.getElementById('nums').innerHTML = htmlOr(panel.nums_html, 'nums');
  document.getElementById('chart-title').innerHTML = shortChartTitle(htmlOr(panel.chart_title_html, 'chart'));
  const note = document.getElementById('chart-note');
  if (isMissing(panel.chart_note)) {
    note.innerHTML = noData('chart');
  } else {
    // chart_note is plain text; it gets the note style of the dashboard (11.5 px, #4C5868).
    note.innerHTML = `<div class="chart-note-text">${escapeHtml(panel.chart_note)}</div>`;
  }
  const legend = document.getElementById('legend');
  legend.classList.remove('has-shares');
  legend.innerHTML = htmlOr(data.legend[state.view], 'legend');
  if (!isMissing(data.legend[state.view]) && !isMissing(panel.nums_html)) {
    mergeShares(legend, document.getElementById('nums'));
  }
}

export function setupPanels(startupData) {
  data = startupData;
  document.getElementById('map-title').textContent = data.meta.map_title || '';
  drawPlace();
  drawView();
  onStateChange((s, changed) => {
    if (changed.fips) {
      drawPlace();
    }
    if (changed.fips || changed.view || changed.topic) {
      drawView();
    }
  });
}
