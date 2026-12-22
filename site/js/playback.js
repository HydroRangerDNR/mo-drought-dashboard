// Drought Monitor playback (Drought Monitor view only): a play button on the map animates each county's worst category
// (the 10% rule of the dashboard) week by week over the last 12 months (dm_weekly.json), with the week's date and the
// statewide share in drought, and a slider to drag through the weeks. Stopping returns to the current map.
// The playback takes over the map's colors, so it claims the map (exclusive.js): a feature module that takes over the
// map ends the playback, and starting the playback ends that module's takeover.
import { loadJSON } from './data.js';
import { claimMap, releaseMap } from './exclusive.js';
import { iconButton, icon } from './icons.js';
import { setViewShapesHidden } from './map-views.js';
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
let active = false;

function colorFor(k) {
  return Number.isInteger(k) && k >= 0 && k < weekly.colors.length ? weekly.colors[k] : null;
}

function drawWeek(index) {
  week = index;
  range.value = String(index);
  Object.entries(weekly.county_worst).forEach(([fips, values]) => {
    map.setFeatureState({ source: 'counties', id: fips }, { color: colorFor(values[index]) });
  });
  const share = weekly.state_in_drought[index];
  const date = dayText(weekly.weeks[index]);
  const words = Number.isFinite(share) ? `${Math.round(share)}% of Missouri in drought` : 'Not available';
  const strong = document.createElement('b');
  strong.textContent = date;
  label.replaceChildren(strong, `: ${words}`);
  range.setAttribute('aria-valuetext', `${date}: ${words}`);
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

function play() {
  if (!active) {
    start();
    drawWeek(0);
  } else if (week >= weekly.weeks.length - 1) {
    drawWeek(0);
  }
  setPlayIcon(true);
  timer = setInterval(() => {
    if (week >= weekly.weeks.length - 1) {
      pause();
      return;
    }
    drawWeek(week + 1);
  }, STEP_MS);
}

// Ends the playback and shows the current Drought Monitor map again.
export function stopPlayback() {
  if (!active) {
    return false;
  }
  pause();
  active = false;
  control.classList.remove('playing');
  map.setLayoutProperty('playback', 'visibility', 'none');
  map.removeFeatureState({ source: 'counties' });
  setViewShapesHidden(false);
  releaseMap('playback');
  return true;
}

// Shows the play control in the Drought Monitor view only.
export function showPlaybackFor(view) {
  if (!control) {
    return;
  }
  if (view !== 'dm') {
    stopPlayback();
  }
  control.hidden = view !== 'dm';
}

export async function setupPlayback(theMap, container) {
  map = theMap;
  try {
    weekly = await loadJSON('dm_weekly.json');
  } catch (error) {
    console.warn('Drought Monitor history could not be loaded; playback is off.', error);
    return;
  }
  if (!weekly.weeks || !weekly.weeks.length) {
    return;
  }
  control = document.createElement('div');
  control.className = 'playback map-ui shadow';
  control.setAttribute('role', 'group');
  control.setAttribute('aria-label', 'Drought Monitor, last 12 months');
  playButton = iconButton('play', 'Play');
  setPlayIcon(false);
  playButton.addEventListener('click', () => (timer ? pause() : play()));
  range = document.createElement('input');
  range.type = 'range';
  range.className = 'playback-range';
  range.min = '0';
  range.max = String(weekly.weeks.length - 1);
  range.step = '1';
  range.setAttribute('aria-label', 'Week');
  range.addEventListener('input', () => {
    pause();
    if (!active) {
      start();
    }
    drawWeek(Number(range.value));
  });
  label = document.createElement('div');
  label.className = 'playback-label';
  label.setAttribute('aria-live', 'off');
  const stop = iconButton('close', 'Stop and show the current map', 'map-btn playback-stop');
  stop.addEventListener('click', () => {
    stopPlayback();
    playButton.focus();
  });
  control.append(playButton, range, label, stop);
  container.append(control);
}
