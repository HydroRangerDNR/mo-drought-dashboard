// Drought Monitor look-back (Drought Monitor view only): the last 12 months of the Drought Monitor (dm_weekly.json),
// each county colored by its worst category (the 10% rule of the dashboard). The look-back is always there in this
// view, with no need to press play first: dragging along the chart (chart-scrub.js) or the slider shows that week on the
// map, with its date and the statewide share in drought, and "Back to current" returns to this week's map. The play
// button steps through the weeks.
// Showing a past week takes over the map's colors, so it claims the map (exclusive.js): a feature module that takes
// over the map (Compare) ends the look-back, and showing a past week ends that module's takeover.
import { loadJSON } from './data.js';
import { claimMap, releaseMap } from './exclusive.js';
import { iconButton, icon } from './icons.js';
import { setViewShapesHidden } from './map-views.js';
import { setChartScrubber, refreshScrub } from './chart-scrub.js';
import { dayText } from './text.js';

const STEP_MS = 700;

let map = null;
let weekly = null;
let control = null;
let playButton = null;
let range = null;
let label = null;
let timer = null;
let week = 0;
let active = false;   // a past week is on the map (the class "playing" on the control says so too)

function lastWeek() {
  return weekly.weeks.length - 1;
}

function colorFor(k) {
  return Number.isInteger(k) && k >= 0 && k < weekly.colors.length ? weekly.colors[k] : null;
}

// "Dec 22, 2026: 23% of Missouri in drought", for the week the map shows.
function describe(index) {
  const share = weekly.state_in_drought[index];
  const date = dayText(weekly.weeks[index]);
  const words = Number.isFinite(share) ? `${Math.round(share)}% of Missouri in drought` : 'Not available';
  const strong = document.createElement('b');
  strong.textContent = date;
  if (Number.isFinite(share)) {
    // " of Missouri in drought" in a span of its own, so a phone can show the short form "Dec 22, 2026: 33%".
    const rest = document.createElement('span');
    rest.className = 'playback-long';
    rest.textContent = ' of Missouri in drought';
    label.replaceChildren(strong, `: ${Math.round(share)}%`, rest);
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
  refreshScrub();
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

function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('../css/playback.css', import.meta.url).href;
  document.head.append(link);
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
  addStyleSheet();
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
  week = lastWeek();
  describe(week);
  setChartScrubber('dm', {
    count: () => weekly.weeks.length,
    selected: () => (active ? week : lastWeek()),
    select: showWeek,
  });
}
