// The service worker of the installable app: it lets the dashboard open without a connection.
//  - The app shell (the page, styles, scripts, libraries, fonts and icons, listed below) is stored when the worker is
//    installed, under its VERSION, and served from storage. A new version of the site comes with a new VERSION: the
//    browser installs the new worker next to the old one, the open page shows "Updated. Reload", and the reload
//    switches to it (pwa.js).
//  - The data files (data/...) are always asked from the network first, so a new day shows as soon as there is a
//    connection; each answer is stored, and without a connection the last stored copy is used.
//  - Requests to other sites (Esri map tiles, live USGS and National Weather Service readings) are never touched or
//    stored: they go to the network as without a service worker. Offline, the map draws without its background.

// SHELL START: written by tools/stamp_sw.py from the files of the site; do not edit by hand.
const VERSION = 'ead757a1a7b6';
const SHELL = [
  'css/controls.css',
  'css/fonts.css',
  'css/layout.css',
  'css/map.css',
  'css/mobile.css',
  'css/playback.css',
  'css/print.css',
  'fonts/figtree-latin-variable.woff2',
  'fonts/nunito-sans-latin-400-normal.woff2',
  'fonts/nunito-sans-latin-500-normal.woff2',
  'fonts/nunito-sans-latin-700-normal.woff2',
  'icons/apple-touch-icon.png',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/icon.svg',
  'icons/maskable-512.png',
  'icons/maskable.svg',
  'index.html',
  'js/cards.js',
  'js/chart-panel.js',
  'js/chart-scrub.js',
  'js/chart-time.js',
  'js/connection.js',
  'js/data.js',
  'js/dialogs.js',
  'js/dock/change.js',
  'js/dock/d120-state.js',
  'js/dock/d120.js',
  'js/dock/dcast.js',
  'js/dock/eddi.js',
  'js/dock/flow.js',
  'js/dock/haz.js',
  'js/dock/index.js',
  'js/dock/outlook.js',
  'js/dock/p30.js',
  'js/dock/pdsi.js',
  'js/dock/plan.js',
  'js/dock/qpf.js',
  'js/dock/r7.js',
  'js/dock/rain-days.js',
  'js/dock/rare.js',
  'js/dock/render.js',
  'js/dock/reports.js',
  'js/dock/res.js',
  'js/dock/soil.js',
  'js/dock/tools.js',
  'js/dock/wlvl.js',
  'js/dock/wtr.js',
  'js/exclusive.js',
  'js/fallback-meta.js',
  'js/features.js',
  'js/features/change.css',
  'js/features/change.js',
  'js/features/compare.css',
  'js/features/compare.js',
  'js/features/dmcard.css',
  'js/features/dmcard.js',
  'js/features/droughtcast.css',
  'js/features/droughtcast.js',
  'js/features/glance.css',
  'js/features/glance.js',
  'js/features/headline.js',
  'js/features/index.js',
  'js/features/plan.css',
  'js/features/plan.js',
  'js/features/print-map.js',
  'js/features/print.js',
  'js/features/rare.css',
  'js/features/rare.js',
  'js/features/reservoirs.js',
  'js/features/tour.css',
  'js/features/tour.js',
  'js/geo.js',
  'js/header.js',
  'js/hydro-charts.js',
  'js/hydro-data.js',
  'js/hydrographs.js',
  'js/icons.js',
  'js/keyboard.js',
  'js/locate.js',
  'js/main.js',
  'js/map-controls.js',
  'js/map-hover.js',
  'js/map-link.js',
  'js/map-select.js',
  'js/map-setup.js',
  'js/map-symbols.js',
  'js/map-views.js',
  'js/menu.js',
  'js/panels.js',
  'js/pills.js',
  'js/playback.js',
  'js/popup.js',
  'js/pwa.js',
  'js/rail-scroll.js',
  'js/scale-bar.js',
  'js/search.js',
  'js/shell.js',
  'js/sidebar.js',
  'js/sources.js',
  'js/state.js',
  'js/story-legend.js',
  'js/text.js',
  'js/time.js',
  'js/view-about.js',
  'js/view-words.js',
  'manifest.webmanifest',
  'vendor/chart.js/chart.umd.min.js',
  'vendor/maplibre-gl/maplibre-gl-worker.mjs',
  'vendor/maplibre-gl/maplibre-gl.css',
  'vendor/maplibre-gl/maplibre-gl.mjs',
];
// SHELL END

const SHELL_CACHE = `shell-${VERSION}`;
const DATA_CACHE = 'data';
// The data the page needs to start, stored at install so the app opens offline after a single visit. The map views'
// files and the files of the bottom charts (meta.chart_files, meta.dock_files) are added from meta.json, and each lake's record from the Reservoirs
// view; streamgage and well records (data/hydro/) and the Compare weeks (data/compare/<date>.geojson) are stored as
// they are opened.
const START_DATA = [
  'meta.json', 'places.json', 'panels.json', 'legend.json', 'chart.json', 'counties.geojson', 'outline.geojson',
  'gages.geojson', 'wells.geojson', 'dm_weekly.json', 'rail_lines.json', 'hover.json',
  // The feature modules' own data: the Drought forecast weeks, the Compare week list, the Missouri River system.
  'dcast/sites.json', 'compare/index.json', 'reservoirs/mo_river_system.json',
];
const LAKES_VIEW = 'views/res.geojson'; // its points' ids name the lake records, reservoirs/<id>.json
// A data answer slower than this is replaced by the stored copy, when there is one (a weak connection should not
// leave the page waiting); the network answer still updates the stored copy when it arrives.
const DATA_TIMEOUT_MS = 6000;
const SITE_VIEWS = new Set(['flow', 'wlvl', 'wtr']);

const DATA_PATH = new URL('data/', self.registration.scope).pathname;

// The data files a meta.json names: each map view's shapes (the same names map-views.js asks for) and each chart
// that has files of its own (meta.chart_files, and meta.dock_files for the charts of js/dock/).
function viewFiles(meta) {
  const info = meta.view_info || {};
  const views = (meta.view_buttons || [])
    .map((button) => button.key)
    .filter((key) => !SITE_VIEWS.has(key))
    .map((key) => {
      const view = info[key] || {};
      return view.file || `views/${key}.${view.kind === 'counties' ? 'json' : 'geojson'}`;
    });
  return views.concat(Object.values(meta.chart_files || {}), meta.dock_files || []);
}

// The lake records the Reservoirs pop-ups read (reservoirs.js), one per point of the Reservoirs view.
async function lakeFiles(lakesAnswer) {
  const lakes = lakesAnswer ? await lakesAnswer.json().catch(() => null) : null;
  return ((lakes && lakes.features) || [])
    .map((f) => f.properties && f.properties.id)
    .filter(Boolean)
    .map((id) => `reservoirs/${encodeURIComponent(id)}.json`);
}

// Stores the start data, one file at a time, skipping any that cannot be loaded (rail_lines.json is optional, and a
// missing file must not stop the app from installing).
async function storeStartData() {
  const cache = await caches.open(DATA_CACHE);
  const store = async (path) => {
    try {
      const response = await fetch(`data/${path}`);
      if (response.ok) {
        await cache.put(`data/${path}`, response.clone());
        return response;
      }
    } catch (error) {
      // offline or failed: stored later, when the page asks for it
    }
    return null;
  };
  const answers = await Promise.all(START_DATA.map(store));
  const meta = answers[0] ? await answers[0].json().catch(() => null) : null;
  if (meta) {
    const files = viewFiles(meta);
    const viewAnswers = await Promise.all(files.map(store));
    const lakes = viewAnswers[files.indexOf(LAKES_VIEW)] || null;
    await Promise.all((await lakeFiles(lakes)).map(store));
  }
}

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const shell = await caches.open(SHELL_CACHE);
    await shell.addAll(SHELL);
    await storeStartData();
  })());
});

// The page's "Reload" button asks the waiting new version to take over.
self.addEventListener('message', (event) => {
  if (event.data === 'skip-waiting') {
    self.skipWaiting();
  }
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((name) => name.startsWith('shell-') && name !== SHELL_CACHE)
      .map((name) => caches.delete(name)));
    // Serve the open page at once (on the first visit it opened before this worker), so the files it asks for from
    // now on are stored too.
    await self.clients.claim();
  })());
});

// Tells the page whether its data came from the network or, because the network failed, from storage (connection.js
// shows the offline notice from this, also when the browser still thinks it is online).
async function tell(clientId, source) {
  const client = clientId && await self.clients.get(clientId);
  if (client) {
    client.postMessage({ type: 'data-source', source });
  }
}

// Network first: the answer is stored and returned; without a connection (or after DATA_TIMEOUT_MS, when a copy is
// stored), the stored copy is returned. Keys leave out the query string, so one copy is kept per file.
async function networkFirst(request, clientId) {
  const cache = await caches.open(DATA_CACHE);
  const key = request.url.split('?')[0];
  const fromNetwork = fetch(request).then(async (response) => {
    if (response.ok) {
      await cache.put(key, response.clone());
    }
    tell(clientId, 'network');
    return response;
  }, (error) => {
    tell(clientId, 'stored');
    throw error;
  });
  const stored = await cache.match(key);
  if (!stored) {
    return fromNetwork;
  }
  const late = new Promise((resolve) => {
    setTimeout(() => resolve(stored), DATA_TIMEOUT_MS);
  });
  return Promise.race([fromNetwork.catch(() => stored), late]);
}

// The shell: the stored copy (any address of the page itself gets the stored index.html); a file not in the shell
// goes to the network.
async function shellFirst(request) {
  const cache = await caches.open(SHELL_CACHE);
  const stored = request.mode === 'navigate'
    ? await cache.match('index.html')
    : await cache.match(request, { ignoreSearch: true });
  return stored || fetch(request);
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) {
    return;
  }
  if (url.pathname.startsWith(DATA_PATH)) {
    event.respondWith(networkFirst(request, event.clientId));
  } else {
    event.respondWith(shellFirst(request));
  }
});
