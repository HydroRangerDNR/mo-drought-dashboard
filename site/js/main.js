// Starts the page: reads the data, draws the header, sidebar and panels, sets up the keyboard shortcuts, then builds
// the map and its controls. Each part lives in its own file; this one only connects them. A missing data file or a
// browser that cannot draw the map never stops the other parts: each shows what it has, or its "no data" sentence.
import { loadStartupData, loadJSON, loadOptional } from './data.js';
import { initState, state, setState, onStateChange } from './state.js';
import { setupHeader } from './header.js';
import { setupSidebar } from './sidebar.js';
import { setupPanels } from './panels.js';
import { setupChart } from './chart-panel.js';
import { setupSources, openSources } from './sources.js';
import { createMap } from './map-setup.js';
import { setupMapControls } from './map-controls.js';
import { setupScaleBar } from './scale-bar.js';
import { setupViews, showView } from './map-views.js';
import {
  setupSelection, selectCounty, zoomToSelection, zoomToItem, panToItem, highlightSite,
} from './map-select.js';
import { setupPopup, closePopup } from './popup.js';
import { setupSearch, openSearch, closeSearch } from './search.js';
import { setupLocate } from './locate.js';
import { setupPlayback, showPlaybackFor, stopPlayback } from './playback.js';
import { setupKeyboard } from './keyboard.js';
import { EMPTY } from './geo.js';

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// The FIPS codes the data files know (a shared link to any other county opens statewide).
function placeCodes(data) {
  return [...Object.keys(data.places), ...Object.keys(data.panels)];
}

// Shown in place of the map when its county shapes cannot be loaded or the browser cannot draw maps (no WebGL).
function showMapError() {
  const message = document.createElement('p');
  message.className = 'map-error';
  message.setAttribute('role', 'status');
  message.textContent = 'The map could not be loaded. Please reload the page.';
  document.getElementById('map-wrap').append(message);
}

async function setupMap(data) {
  const [counties, outline] = await Promise.all([loadJSON('counties.geojson'), loadOptional('outline.geojson')]);
  const map = await createMap(document.getElementById('map'), data.meta, counties, outline || EMPTY);
  const wrap = document.getElementById('map-wrap');
  const controls = setupMapControls(wrap, map, {
    zoomToSelection,
    clearSelection: () => {
      closePopup();
      setState({ fips: data.meta.statewide_fips });
    },
  }, { reducedMotion });
  setupScaleBar(map, wrap);

  setupPopup(controls.topLeft, {
    onShow: highlightSite,
    onClose: () => highlightSite(null),
    onZoomTo: zoomToItem,
    onPanTo: panToItem,
    fallbackFocus: () => map.getCanvas(),
  });
  setupSearch(controls.topRight, counties.features, (fips, from) => selectCounty(fips, { returnFocus: from }));
  setupLocate(controls.topRight, counties, (fips, from) => selectCounty(fips, { returnFocus: from }));
  setupViews(map, reducedMotion);
  setupSelection(map, data.meta, counties, controls.tooltip, { reducedMotion });
  await setupPlayback(map, controls.bottom);

  const followView = () => {
    showPlaybackFor(state.view);
    showView(state.view);
  };
  const followPlace = () => controls.showSelectionTools(state.fips !== data.meta.statewide_fips);
  followView();
  followPlace();
  onStateChange((s, changed) => {
    if (changed.view) {
      followView();
    }
    if (changed.fips) {
      followPlace();
    }
  });
  return map;
}

async function start() {
  const data = await loadStartupData();
  initState(data.meta, placeCodes(data));
  setupHeader(data.meta, openSources);
  setupSidebar(data.meta);
  setupPanels(data);
  setupSources(data.meta, data.places);
  setupChart(data.meta);
  // The shortcuts work without the map too; the map's own actions do nothing until the map exists.
  setupKeyboard({
    topics: data.meta.topics,
    openSearch,
    sourcesOpen: () => document.getElementById('sources').open,
    closeOverlays: () => closeSearch() || closePopup() || stopPlayback(),
    goStatewide: () => setState({ fips: data.meta.statewide_fips }),
  });
  try {
    // For the automated tests: lets them wait until the map has finished drawing.
    window.droughtMap = await setupMap(data);
  } catch (error) {
    console.warn('The map could not be set up.', error);
    showMapError();
  }
  document.documentElement.dataset.ready = 'true';
}

start();
