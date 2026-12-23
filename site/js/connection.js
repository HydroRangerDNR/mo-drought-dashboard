// Whether the page is working without a connection. The browser's navigator.onLine alone is not enough: it can say
// "online" while no request gets through (a network without internet access), so the service worker (sw.js) also
// reports each time it answers a data request from storage because the network failed, and each time the network
// answers again.
let networkFailed = false;
const listeners = [];

// What a part of the page says when its data cannot be loaded without a connection.
export const NEEDS_CONNECTION = 'Needs a connection.';
// While the network has failed, check now and then whether it answers again (a light request that the service
// worker lets through to the network), so the offline notice goes away once it does.
const RECHECK_MS = 10000;
let recheckTimer = 0;

export function isOffline() {
  return !navigator.onLine || networkFailed;
}

// listener(offline): called when the answer of isOffline() may have changed.
export function onConnectionChange(listener) {
  listeners.push(listener);
}

function changed() {
  listeners.forEach((listener) => listener(isOffline()));
  clearTimeout(recheckTimer);
  if (networkFailed) {
    recheckTimer = setTimeout(recheck, RECHECK_MS);
  }
}

async function recheck() {
  try {
    const answer = await fetch('data/meta.json', { method: 'HEAD', cache: 'no-store' });
    networkFailed = !answer.ok;
  } catch (error) {
    networkFailed = true;
  }
  changed();
}

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', (event) => {
    const message = event.data || {};
    if (message.type === 'data-source' && networkFailed !== (message.source === 'stored')) {
      networkFailed = message.source === 'stored';
      changed();
    }
  });
  // Deliver the worker's messages from now on; this module loads before the page asks for any data.
  navigator.serviceWorker.startMessages();
}
window.addEventListener('online', () => {
  networkFailed = false;
  changed();
  recheck();
});
window.addEventListener('offline', changed);
