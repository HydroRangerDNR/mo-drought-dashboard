// The text panels: the story card (headline, takeaway, legend), the data card (numbers, "About this map") and the dock's
// line above the chart (its title, color key and note; chart-panel.js says what they are). Each view has a takeaway and
// numbers about its own dataset (panels.json); the Drought Monitor's takeaway is the place's (places.json). Their HTML
// is written by the data pipeline (places.json, panels.json, legend.json, and the optional rail_lines.json under the
// takeaway) and is inserted as HTML. A missing piece shows the dashboard's own "no data" sentence (meta.no_data), never
// a blank. features/headline.js replaces the headline drawn here with the view's own on every other view.
import { state, onStateChange } from './state.js';
import { escapeHtml, isMissing } from './text.js';
import { mergeShares } from './story-legend.js';
import { drawAbout } from './view-about.js';
import { hasDockChart } from './dock/render.js';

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

// The place's extra lines (rail_lines.json: the NWS drought statements), under a thin rule; nothing when the place has
// none. They are about drought as a whole, so only the views about that show them.
const RAIL_LINE_VIEWS = ['dm', 'plan', 'haz'];

function railLinesHtml() {
  if (!RAIL_LINE_VIEWS.includes(state.view)) {
    return '';
  }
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
  drawHero(data.places[state.fips]);
}

// The paragraph under the headline: the place's takeaway on the Drought Monitor (with its four then-and-now numbers), the
// view's own on every other view, which never borrows the Drought Monitor's.
function drawTake(panel) {
  const place = data.places[state.fips];
  const take = document.getElementById('take');
  const lines = railLinesHtml();
  take.innerHTML = (state.view === 'dm' ? htmlOr(place && place.take_html, 'take') : htmlOr(panel.take_html, 'nums')) + lines;
  shortenWeeks(take);
  take.classList.toggle('has-lines', Boolean(lines));
}

// A view whose numbers are long (meta.view_info[view].rail = "tall") marks its data card, whose tables then keep their
// four columns (layout.css .rail-tall).
function setRailHeight() {
  const info = (data.meta.view_info || {})[state.view] || {};
  document.querySelector('.rail').classList.toggle('rail-tall', info.rail === 'tall');
}

// The dock's line for a chart of the view's own (js/dock/README.md): its title, color key and note. An empty object
// clears the line. (Plain text; the title gets the style of the pipeline's titles.)
export function setChartLine({ title = '', note = '', key = [] }) {
  const box = document.getElementById('chart-title');
  box.innerHTML = title ? `<div>${escapeHtml(title)}</div>` : '';
  box.title = [title, note].filter(Boolean).join('. ');
  document.getElementById('chart-key').replaceChildren(...key.map(({ color, text, mark = 'box' }) => {
    const item = document.createElement('span');
    item.className = 'key-item';
    const swatch = document.createElement('i');
    swatch.className = `key-mark key-${mark}`;
    swatch.style.setProperty('--key', color);
    item.append(swatch, text);
    return item;
  }));
  document.getElementById('chart-note').innerHTML = note ? `<div class="chart-note-text">${escapeHtml(note)}</div>` : '';
}

// The dock's line for the topic's chart, as the pipeline wrote it (as in mock-up v4); the tooltip holds the title
// whole if it is cut off.
export function drawChartLine() {
  const panel = ((data.panels[state.fips] || {})[state.view]) || {};
  document.getElementById('chart-key').replaceChildren();
  const chartTitle = document.getElementById('chart-title');
  chartTitle.innerHTML = htmlOr(panel.chart_title_html, 'chart');
  chartTitle.title = chartTitle.textContent.trim();
  // chart_note is plain text; it gets the note style of the dashboard (11.5 px, #4C5868).
  document.getElementById('chart-note').innerHTML = isMissing(panel.chart_note) ? noData('chart')
    : `<div class="chart-note-text">${escapeHtml(panel.chart_note)}</div>`;
}

// A legend's note starts with the dot that parts it from the title (" · To Dec 30"). The dot gets an element of its own,
// because on a wide screen the note has its own line, which would start with it (layout.css .legend-dot).
function partTitleDot(legend) {
  const note = legend.querySelector(':scope > div:first-child > span + span');
  const text = note ? note.textContent : '';
  if (text.startsWith(' · ')) {
    const dot = document.createElement('span');
    dot.className = 'legend-dot';
    dot.textContent = ' · ';
    note.replaceChildren(dot, text.slice(3));
  }
}

// Better or worse (features/change.js) is a mode of the Drought Monitor view; it marks the page with change-on.
function drawAboutNow() {
  drawAbout(document.documentElement.classList.contains('change-on') ? 'change' : state.view);
}

function drawView() {
  // For the styles: which view is on screen (layout.css keeps the Drought Monitor headline off the other views).
  document.documentElement.dataset.view = state.view;
  setRailHeight();
  drawAboutNow();
  const panel = ((data.panels[state.fips] || {})[state.view]) || {};
  drawTake(panel);
  document.getElementById('nums').innerHTML = htmlOr(panel.nums_html, 'nums');
  if (!hasDockChart(state.view)) {
    drawChartLine();
  }
  const legend = document.getElementById('legend');
  legend.classList.remove('has-shares');
  legend.innerHTML = htmlOr(data.legend[state.view], 'legend');
  partTitleDot(legend);
  if (!isMissing(data.legend[state.view]) && !isMissing(panel.nums_html)) {
    mergeShares(legend, document.getElementById('nums'));
  }
}

export function setupPanels(startupData) {
  data = startupData;
  document.getElementById('map-title').textContent = data.meta.map_title || '';
  drawPlace();
  drawView();
  new MutationObserver(drawAboutNow).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  onStateChange((s, changed) => {
    if (changed.fips) {
      drawPlace();
    }
    if (changed.fips || changed.view || changed.topic) {
      drawView();
    }
  });
}
