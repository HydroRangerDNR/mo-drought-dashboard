// Drought Monitor look-back (Drought Monitor view only): the last 12 months of the Drought Monitor (dm_weekly.json),
// each county colored by its worst category (the 10% rule of the dashboard). The look-back is always there in this
// view, with no need to press play first: dragging along the chart (chart-scrub.js) or the slider shows that week on the
// map, with its date and the statewide share in drought, and "Back to current" returns to this week's map. The play
// button steps through the weeks.
// With a county selected, the week's words are the county's ("Dec 22, 2026: Howell 100% in drought (D3)"), from the
// same chart data the county's chart draws. While a past week is shown, the story card's legend gives each category's
// share that week with a "Showing Jun 9, 2026" badge, a dashed line keeps this week's severe-or-worse (D2+) areas in
// view on the map, and a 'dd:week' event ({ detail: { week } }, week an ISO date or null for this week) tells the
// story card's headline (features/headline.js) which week is shown, so it gives that week's share in drought.
// Showing a past week takes over the map's colors, so it claims the map (exclusive.js): a feature module that takes
// over the map (Compare) ends the look-back, and showing a past week ends that module's takeover.
import { loadJSON } from './data.js';
import { state, onStateChange, isStatewide } from './state.js';
import { currentChartSeries } from './chart-panel.js';
import { claimMap, releaseMap } from './exclusive.js';
import { iconButton, icon } from './icons.js';
import { setViewShapesHidden } from './map-views.js';
import { setChartScrubber, refreshScrub } from './chart-scrub.js';
import { dayText } from './text.js';

const STEP_MS = 700;
const NOW_LINE = 'lookback-now';   // the map layer of this week's D2+ outline
const NOW_LINE_FROM = 2;           // D2 Severe drought and worse

let map = null;
let weekly = null;
let control = null;
let playButton = null;
let range = null;
let label = null;
let timer = null;
let week = 0;
let active = false;   // a past week is on the map (the class "playing" on the control says so too)
let places = {};      // places.json: county names for the week's words

function lastWeek() {
  return weekly.weeks.length - 1;
}

function colorFor(k) {
  return Number.isInteger(k) && k >= 0 && k < weekly.colors.length ? weekly.colors[k] : null;
}

// The selected place's share of each category in week `index` (D0 to D4, in percent), from the chart's data; null
// when the chart has no such week for the place. dm_weekly.json and the Drought chart cover the same weeks.
function chartShares(index) {
  const data = currentChartSeries();
  if (!data || data.key !== 'Drought' || data.weeks[index] !== weekly.weeks[index]) {
    return null;
  }
  return data.series.map((s) => s.values[index]);
}

function percentText(value) {
  return value > 0 && value < 0.5 ? '<1%' : `${Math.round(value)}%`;
}

// A county's words: its share in drought (D1 or worse) and its category by the 10% rule that week.
function countyWords(index) {
  const shares = chartShares(index);
  const name = (places[state.fips] || {}).county || 'The county';
  if (!shares) {
    return 'Not available';
  }
  const inDrought = shares.slice(1).reduce((sum, v) => sum + (Number.isFinite(v) ? v : 0), 0);
  const worst = (weekly.county_worst[state.fips] || [])[index];
  const category = Number.isInteger(worst) && worst >= 0 ? ` (D${worst})` : '';
  return `${name} ${percentText(inDrought)} in drought${category}`;
}

function statewideWords(index) {
  const share = weekly.state_in_drought[index];
  return Number.isFinite(share) ? `${Math.round(share)}% of Missouri in drought` : 'Not available';
}

// "Dec 22, 2026: 23% of Missouri in drought" (or the county's words), for the week the map shows.
function describe(index) {
  const date = dayText(weekly.weeks[index]);
  const words = isStatewide() ? statewideWords(index) : countyWords(index);
  const strong = document.createElement('b');
  strong.textContent = date;
  // The words after the share (" of Missouri in drought", " in drought (D3)") go in a span of their own, so a phone
  // can show the short form "Dec 22, 2026: 33%" or "Dec 22, 2026: Howell 100%" beside the Compare button.
  const parts = /^(.*?%)(.+)$/.exec(words);
  if (parts) {
    const rest = document.createElement('span');
    rest.className = 'playback-long';
    rest.textContent = parts[2];
    label.replaceChildren(strong, `: ${parts[1]}`, rest);
  } else {
    label.replaceChildren(strong, `: ${words}`);
  }
  range.value = String(index);
  range.setAttribute('aria-valuetext', `${date}: ${words}`);
}

function drawWeek(index) {
  week = index;
  Object.entries(weekly.county_worst).forEach(([fips, values]) => {
    map.setFeatureState({ source: 'counties', id: fips }, { color: colorFor(values[index]) });
  });
  describe(index);
  markLegend(index);
  showNowLine(true);
  tellWeek(weekly.weeks[index]);
  refreshScrub();
}

function tellWeek(isoDay) {
  window.dispatchEvent(new CustomEvent('dd:week', { detail: { week: isoDay } }));
}

// ------------------------------------------------------------------ the story card's legend
// The legend (data/legend.json, drawn by panels.js) names each category; while a past week is shown, each name gets
// that week's share and the legend a badge with the week's date. panels.js draws the legend again for a new place, so
// a watcher puts them back.
function legendBox() {
  return document.getElementById('legend');
}

function clearLegend() {
  const box = legendBox();
  if (box) {
    box.querySelectorAll('.lookback-share, .lookback-badge, .lookback-note').forEach((el) => el.remove());
    box.classList.remove('is-lookback');
  }
}

function markLegend(index) {
  const box = legendBox();
  clearLegend();
  const shares = chartShares(index);
  if (!box || !shares) {
    return;
  }
  const badge = document.createElement('div');
  badge.className = 'lookback-badge';
  badge.textContent = `Showing ${dayText(weekly.weeks[index])}`;
  const note = document.createElement('div');
  note.className = 'lookback-note';
  note.textContent = 'Dashed line: D2+ now';
  note.title = `The dashed line on the map: severe drought or worse on ${dayText(weekly.weeks[lastWeek()])}`;
  box.prepend(badge, note);
  // This week's shares (story-legend.js) give way to the past week's, so the legend never shows two weeks at once.
  box.classList.add('is-lookback');
  // The category names are dm_weekly.json's names ("D2 Severe drought"): leaf elements in the pipeline's legend, or
  // the .legend-label of the legend with shares, which keeps " drought" in a span of its own for phones.
  [...box.querySelectorAll('span, div, td')]
    .filter((el) => (el.matches('.legend-label') || !el.children.length) && weekly.names.includes(el.textContent.trim()))
    .forEach((el) => {
      // A blank in the chart is a week with none of that category (the chart's note: blank weeks = no drought).
      const value = shares[weekly.names.indexOf(el.textContent.trim())];
      const share = document.createElement('span');
      share.className = 'lookback-share';
      share.textContent = ` ${percentText(Number.isFinite(value) ? value : 0)}`;
      el.after(share);
    });
}

function watchLegend() {
  const box = legendBox();
  if (!box) {
    return;
  }
  new MutationObserver(() => {
    if (active && !box.querySelector('.lookback-badge')) {
      markLegend(week);
    }
  }).observe(box, { childList: true });
}

// ------------------------------------------------------------------ this week's D2+ areas, dashed, on the past map
// Drawn from the Drought Monitor view's own shapes (source 'view-dm', map-views.js), under the place names.
function showNowLine(shown) {
  if (!map.getSource('view-dm')) {
    return;
  }
  if (!map.getLayer(NOW_LINE)) {
    // Just over the past week's county colors (the 'playback' layer), under the rivers, county lines and labels.
    const above = map.getLayer('rivers') ? 'rivers' : undefined;
    map.addLayer({
      id: NOW_LINE,
      type: 'line',
      source: 'view-dm',
      filter: ['>=', ['get', 'cls'], NOW_LINE_FROM],
      layout: { visibility: 'none', 'line-join': 'round' },
      paint: { 'line-color': '#1F2F45', 'line-width': 2, 'line-dasharray': [2.5, 2] },
    }, above);
  }
  map.setLayoutProperty(NOW_LINE, 'visibility', shown ? 'visible' : 'none');
}

function setPlayIcon(playing) {
  playButton.replaceChildren(icon(playing ? 'pause' : 'play'));
  const text = playing ? 'Pause' : 'Play the last 12 months of the Drought Monitor';
  playButton.setAttribute('aria-label', text);
  playButton.title = text;
}

function pause() {
  clearInterval(timer);
  timer = null;
  setPlayIcon(false);
}

function start() {
  claimMap('playback', stopPlayback);
  active = true;
  control.classList.add('playing');
  setViewShapesHidden(true);
  map.setLayoutProperty('playback', 'visibility', 'visible');
}

// Shows week `index` on the map, as a drag on the chart or the slider asks. The latest week is this week's map, so
// dragging back to it returns to the current map.
function showWeek(index) {
  pause();
  if (index >= lastWeek()) {
    stopPlayback();
    return;
  }
  if (!active) {
    start();
  }
  drawWeek(index);
}

function play() {
  // From the first week, unless the reader has dragged to a past week to start from.
  if (!active) {
    start();
    drawWeek(0);
  } else if (week >= lastWeek()) {
    drawWeek(0);
  }
  setPlayIcon(true);
  timer = setInterval(() => {
    if (week >= lastWeek()) {
      pause();
      return;
    }
    drawWeek(week + 1);
  }, STEP_MS);
}

// Ends the look-back and shows the current Drought Monitor map again.
export function stopPlayback() {
  if (!active) {
    return false;
  }
  pause();
  active = false;
  week = lastWeek();
  control.classList.remove('playing');
  map.setLayoutProperty('playback', 'visibility', 'none');
  map.removeFeatureState({ source: 'counties' });
  setViewShapesHidden(false);
  releaseMap('playback');
  describe(lastWeek());
  clearLegend();
  showNowLine(false);
  tellWeek(null);
  refreshScrub();
  return true;
}

// Shows the look-back in the Drought Monitor view only.
export function showPlaybackFor(view) {
  if (!control) {
    return;
  }
  if (view !== 'dm') {
    stopPlayback();
  }
  control.hidden = view !== 'dm';
}

function makeRange() {
  const input = document.createElement('input');
  input.type = 'range';
  input.className = 'playback-range';
  input.min = '0';
  input.max = String(lastWeek());
  input.step = '1';
  input.setAttribute('aria-label', 'Drought Monitor week');
  input.addEventListener('input', () => showWeek(Number(input.value)));
  return input;
}

function makeBackButton() {
  const back = document.createElement('button');
  back.type = 'button';
  back.className = 'playback-stop';
  back.textContent = 'Back to current';
  back.title = 'Show this week\'s Drought Monitor map again';
  back.addEventListener('click', () => {
    stopPlayback();
    playButton.focus();
  });
  return back;
}

// container: the map's frame. In the 1A v4 layout the look-back sits in the bottom dock's button row, over the chart
// it scrubs, when the page has that row (#dock-modes).
export async function setupPlayback(theMap, container) {
  map = theMap;
  try {
    weekly = await loadJSON('dm_weekly.json');
  } catch (error) {
    console.warn('Drought Monitor history could not be loaded; the look-back is off.', error);
    return;
  }
  if (!weekly.weeks || !weekly.weeks.length) {
    return;
  }
  control = document.createElement('div');
  control.className = 'playback lookback map-ui shadow';
  control.setAttribute('role', 'group');
  control.setAttribute('aria-label', 'Drought Monitor, last 12 months');
  playButton = iconButton('play', 'Play');
  setPlayIcon(false);
  playButton.addEventListener('click', () => (timer ? pause() : play()));
  range = makeRange();
  label = document.createElement('div');
  label.className = 'playback-label';
  label.setAttribute('aria-live', 'off');
  control.append(playButton, range, label, makeBackButton());
  const dockRow = document.getElementById('dock-modes');
  if (dockRow) {
    control.classList.add('in-dock');
    dockRow.append(control);
  } else {
    container.append(control);
  }
  places = await loadJSON('places.json').catch(() => ({}));
  week = lastWeek();
  describe(week);
  watchLegend();
  // A new place: the week's words and the legend's shares become that place's.
  onStateChange((s, changed) => {
    if (changed.fips) {
      describe(active ? week : lastWeek());
      if (active) {
        markLegend(week);
      }
    }
  });
  setChartScrubber('dm', {
    count: () => weekly.weeks.length,
    selected: () => (active ? week : lastWeek()),
    select: showWeek,
    chartDrawn: () => describe(active ? week : lastWeek()),
  });
}
