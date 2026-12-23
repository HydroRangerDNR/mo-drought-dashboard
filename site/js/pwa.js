// The installable app (see sw.js): registers the service worker, shows the offline notice over the map title, and the
// "Updated. Reload" prompt when a new version of the site has been installed in the background.
// The service worker is registered only on https (GitHub Pages) or on this computer (localhost), as browsers require.
import { isOffline, onConnectionChange } from './connection.js';

const UPDATE_CHECK_MS = 60 * 60 * 1000; // an app window left open for days still learns of a new version

let banner = null;
let mapTitle = null;
let offlineText = '';
let reloadAsked = false; // the reader pressed "Reload": reload once the new version has taken over

// "You're offline. Showing data from Dec 22, 7:27 AM." (the date of the "Data refreshed" line).
function offlineSentence(meta) {
  const when = String(meta.subtitle || '').replace(/^Data refreshed\s*/i, '').trim();
  return when ? `You're offline. Showing data from ${when}.` : "You're offline.";
}

// The notice sits over the map's title line (same place and height), so nothing on the page moves.
function showOffline(offline) {
  if (offline) {
    banner.textContent = offlineText;
    banner.style.height = `${mapTitle.offsetHeight}px`;
  }
  banner.hidden = !offline;
  mapTitle.style.visibility = offline ? 'hidden' : '';
}

// ------------------------------------------------------------------ "Updated. Reload"
// How long "Reload" waits for the new version to take over before it reloads the page anyway (the new version then
// takes over on that load).
const RELOAD_FALLBACK_MS = 4000;

function showUpdate(worker) {
  const prompt = document.getElementById('update-prompt');
  const reload = document.getElementById('update-reload');
  prompt.hidden = false;
  reload.onclick = () => {
    reload.disabled = true;
    reloadAsked = true;
    worker.postMessage('skip-waiting');
    setTimeout(() => window.location.reload(), RELOAD_FALLBACK_MS);
  };
}

function canRegister() {
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname);
  return 'serviceWorker' in navigator && (window.location.protocol === 'https:' || local);
}

async function register() {
  let registration;
  try {
    registration = await navigator.serviceWorker.register('sw.js');
  } catch (error) {
    console.warn('The offline app could not be set up in this browser.', error);
    return;
  }
  if (!registration) {
    // A browser set to block service workers can answer without one.
    return;
  }
  // After "Reload", the page reloads once the new version has taken over. (The first worker also takes over the page
  // it was installed from; that needs no reload.)
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (reloadAsked) {
      reloadAsked = false;
      window.location.reload();
    }
  });
  // A new version already waiting (installed during an earlier visit), or one that installs while the page is open.
  if (registration.waiting && navigator.serviceWorker.controller) {
    showUpdate(registration.waiting);
  }
  registration.addEventListener('updatefound', () => {
    const worker = registration.installing;
    worker.addEventListener('statechange', () => {
      if (worker.state === 'installed' && navigator.serviceWorker.controller) {
        showUpdate(worker);
      }
    });
  });
  const check = () => registration.update().catch(() => {});
  setInterval(check, UPDATE_CHECK_MS);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') check();
  });
}

export function setupApp(meta) {
  banner = document.getElementById('offline-banner');
  mapTitle = document.getElementById('map-title');
  offlineText = offlineSentence(meta);
  showOffline(isOffline());
  onConnectionChange(showOffline);
  if (canRegister()) {
    register();
  }
}
