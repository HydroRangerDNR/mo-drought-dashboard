// Starts the page: reads the data, draws the header, sidebar and panels, sets up the menu and the keyboard shortcuts,
// builds the map and its controls, then starts the feature modules (features.js). Each part lives in its own file;
// this one only connects them. A missing data file or a browser that cannot draw the map never stops the other parts:
// each shows what it has, or its "no data" sentence.
import { loadStartupData, loadJSON, loadOptional } from './data.js';
import { initState, state, setState, onStateChange, requestedView } from './state.js';
import { setupHeader, drawHeader } from './header.js';
import { setupSidebar, drawSidebar } from './sidebar.js';
import { FALLBACK_META } from './fallback-meta.js';
import { setupPanels } from './panels.js';
import { setupRailScroll } from './rail-scroll.js';
import { setupChart, preloadCharts } from './chart-panel.js';
import { setupSources, openSources } from './sources.js';
import { createMap, fitHome, refitHomeIfUnmoved } from './map-setup.js';
import { setupMapControls } from './map-controls.js';
import { setupScaleBar } from './scale-bar.js';
import { setupViews, showView, preloadViews, isSiteView } from './map-views.js';
import { setupHover, hoverPlace } from './map-hover.js';
import { setupViewWords } from './view-words.js';
import { connectMap } from './map-link.js';
import { setupHydroWindow } from './hydrographs.js';
import {
  setupSelection, selectCounty, selectSite, selectPoint, openPlace, zoomToSelection, zoomToItem, panToItem, ringSite,
  openModulePopup,
} from './map-select.js';
import { setupMenu, closeMenu } from './menu.js';
import { startFeatures, featureMenuItems, mountFeatureCards, viewHasCards } from './features.js';
import { setupApp } from './pwa.js';
import { setupPopup, closePopup } from './popup.js';
import { setupSearch, openSearch, closeSearch } from './search.js';
import { setupLocate } from './locate.js';
import { setupPlayback, showPlaybackFor, stopPlayback } from './playback.js';
import { endTakeover } from './exclusive.js';
import { setupKeyboard } from './keyboard.js';
import { setupShell } from './shell.js';
import { EMPTY } from './geo.js';

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// The FIPS codes the data files know (a shared link to any other county opens statewide).
function placeCodes(data) {
  return [...Object.keys(data.places), ...Object.keys(data.panels)];
}

// Data files that views read besides their shapes, loaded in idle moments after the first map so that the first
// switch to such a view does not wait for them: the feature modules' data (the Drought forecast weeks, the Compare
// weeks list). The views' charts and their files follow (preloadCharts). The service worker (sw.js) stores all of
// these for offline use.
function viewDataFiles() {
  return ['dcast/sites.json', 'compare/index.json'];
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
    // "Whole state": back to the opening view of Missouri in the open area between the cards.
    wholeState: () => fitHome(map, data.meta.bbox, reducedMotion ? 0 : 500),
  }, { reducedMotion });
  setupScaleBar(map, wrap);

  setupPopup(controls.topLeft, {
    onClose: () => ringSite(null),
    onZoomTo: zoomToItem,
    onPanTo: panToItem,
    fallbackFocus: () => map.getCanvas(),
  });
  const sites = Promise.all([loadOptional('gages.geojson'), loadOptional('wells.geojson'), loadOptional('views/res.geojson')])
    .then(([gages, wells, lakes]) => ({ gages, wells, lakes }));
  // Search lives in the top bar (layout 1A), not on the map.
  setupSearch(document.getElementById('topbar-search'), counties.features, sites, {
    pickCounty: (fips, from) => selectCounty(fips, { returnFocus: from }),
    // A site found by search opens in its own map view (streamflow, or well level unless a well view is showing).
    pickSite: (feature, kind, from) => {
      if (kind === 'lake') {
        selectPoint(feature, 'res', { patch: { topic: 'Streams', view: 'res' }, returnFocus: from });
        return;
      }
      let patch = {};
      if (kind === 'gage' && state.view !== 'flow') {
        patch = { topic: 'Streams', view: 'flow' };
      } else if (kind === 'well' && !['wlvl', 'wtr'].includes(state.view)) {
        patch = { topic: 'Groundwater', view: 'wlvl' };
      }
      selectSite(feature, kind, { patch, returnFocus: from });
    },
  });
  setupLocate(controls.card, counties, (fips, from) => selectCounty(fips, { returnFocus: from }));
  setupViews(map, data.meta, reducedMotion);
  setupViewWords();
  setupHover(map, controls.tooltip, { reducedMotion });
  setupSelection(map, data.meta, counties, {
    reducedMotion,
    extraCards: { mount: mountFeatureCards, wide: viewHasCards },
  });
  connectMap({ point: hoverPlace, open: openPlace });
  setupHydroWindow();
  // The playback is the first mode button of the chart dock.
  // The playback buttons make the dock taller on a phone; fit the opening view again to the open area that is left,
  // unless the reader has already moved the map.
  let touched = false;
  const noteTouch = (event) => {
    if (event.originalEvent) touched = true;
  };
  map.on('movestart', noteTouch);
  await setupPlayback(map, document.getElementById('dock-modes'));
  map.off('movestart', noteTouch);
  if (!touched) {
    fitHome(map, data.meta.bbox);
  }

  const followView = () => {
    showPlaybackFor(state.view);
    showView(state.view);
  };
  const followPlace = () => {
    const place = data.places[state.fips];
    controls.showSelectionTools(state.fips !== data.meta.statewide_fips, place && place.county_name);
  };
  followView();
  followPlace();
  // Once the first map is drawn, get the other views ready in idle moments: this topic's views first.
  map.once('idle', () => {
    const views = data.meta.view_buttons.map((b) => b.key).filter((key) => !isSiteView(key));
    const mine = views.filter((key) => data.meta.view_buttons.find((b) => b.key === key).topic === state.topic);
    preloadViews([...mine, ...views.filter((key) => !mine.includes(key))], viewDataFiles()).then(preloadCharts);
  });
  onStateChange((s, changed) => {
    if (changed.view) {
      followView();
      refitHomeIfUnmoved(map, data.meta.bbox);
    }
    if (changed.fips) {
      followPlace();
    }
  });
  return { map, controls };
}

async function start() {
  // Draw the buttons at once from the built-in copy, and show them once the fonts are in (or after
  // a second at most), so nothing on the page moves when the fonts or the data arrive.
  const asked = requestedView(FALLBACK_META.view_buttons);
  drawHeader(FALLBACK_META.topics, asked.topic);
  drawSidebar(FALLBACK_META, asked.topic, asked.view);
  document.getElementById('map-title').textContent = FALLBACK_META.map_title;
  const dataLoading = loadStartupData();
  await Promise.race([document.fonts.ready, new Promise((resolve) => { setTimeout(resolve, 1000); })]);
  document.documentElement.dataset.shell = 'ready';
  const data = await dataLoading;
  initState(data.meta, placeCodes(data));
  setupHeader(data.meta);
  setupMenu(openSources, featureMenuItems);
  setupSidebar(data.meta);
  setupPanels(data);
  // The cards are shown from here on (layout.css), filled with the data.
  document.documentElement.dataset.panels = 'ready';
  setupRailScroll();
  setupShell();
  setupSources(data.meta, data.places);
  setupChart(data.meta);
  // The shortcuts work without the map too; the map's own actions do nothing until the map exists.
  setupKeyboard({
    topics: data.meta.topics,
    openSearch,
    windowOpen: () => Boolean(document.querySelector('dialog[open]')),
    // Esc closes the menu, the search box or the pop-up first, then ends a takeover of the map (the playback, or a
    // feature module's such as the Compare swipe), and only then returns to statewide.
    closeOverlays: () => closeMenu(true) || closeSearch() || closePopup() || stopPlayback() || endTakeover(),
    goStatewide: () => setState({ fips: data.meta.statewide_fips }),
  });
  let built = { map: null, controls: null };
  try {
    built = await setupMap(data);
    // For the automated tests: lets them wait until the map has finished drawing.
    window.droughtMap = built.map;
  } catch (error) {
    console.warn('The map could not be set up.', error);
    showMapError();
  }
  document.documentElement.dataset.ready = 'true';
  // The installable app: offline notice, update prompt, and the service worker (registered now that the page has
  // loaded its files, so storing them for offline use mostly reads them from the browser's cache).
  setupApp(data.meta);
  // The feature modules start last, so none of them can hold up the page. (A module gets ctx.map === null when the
  // map could not be drawn.)
  const started = await startFeatures({
    map: built.map,
    meta: data.meta,
    reducedMotion,
    controls: built.controls ? built.controls.topRight : null,
    openPopup: openModulePopup,
  });
  // For the automated tests: the names of the feature modules that loaded.
  document.documentElement.dataset.features = started.join(' ');
}

start();
