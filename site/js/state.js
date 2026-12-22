// The page state: which topic, map view and place (county FIPS code, or the statewide code) are showing. Every change
// goes through setState, which checks it against the data, writes it to the address bar so the link can be shared,
// and tells the parts of the page that draw it.
//
// Address format: #topic=Rain&view=p30&county=29019 (county left out for statewide). Each change the user makes adds a
// browser history entry, so Back and Forward step through them.

let meta = null;
let knownPlaces = new Set();
const listeners = [];
// Parts of the address that feature modules keep there (for example compare=2012-08-21 for the Compare swipe):
// name -> value. They are written after topic, view and county, and kept through every change of those.
const moduleParams = new Map();
let openingParams = new URLSearchParams(); // the address the page was opened with, for a module's first look

export const state = { topic: null, view: null, fips: null };

function statewideFips() {
  return meta.statewide_fips || '29000';
}

export function isStatewide() {
  return state.fips === statewideFips();
}

// The map view buttons of a topic, in button order.
export function viewsOf(topic) {
  return meta.view_buttons.filter((button) => button.topic === topic);
}

export function defaultTopic() {
  return meta.topics[0];
}

export function onStateChange(listener) {
  listeners.push(listener);
}

// Turns a requested state into a valid one: an unknown topic falls back to the first topic, a view that is not one of
// the topic's buttons falls back to the topic's first view, an unknown place to statewide.
function cleaned(wanted) {
  const topic = meta.topics.includes(wanted.topic) ? wanted.topic : defaultTopic();
  const views = viewsOf(topic);
  const view = views.some((b) => b.key === wanted.view) ? wanted.view : (views[0] ? views[0].key : null);
  const fips = wanted.fips && knownPlaces.has(wanted.fips) ? wanted.fips : statewideFips();
  return { topic, view, fips };
}

function hashFor(s) {
  const params = new URLSearchParams();
  params.set('topic', s.topic);
  params.set('view', s.view);
  if (s.fips !== statewideFips()) {
    params.set('county', s.fips);
  }
  moduleParams.forEach((value, name) => params.set(name, value));
  return `#${params.toString()}`;
}

// A feature module's part of the address: its value now, else the one in the link the page was opened with, else null.
export function addressParam(name) {
  return moduleParams.has(name) ? moduleParams.get(name) : openingParams.get(name);
}

// Sets (or, with null, removes) a feature module's part of the address, without a new browser history entry.
export function setAddressParam(name, value) {
  if (['topic', 'view', 'county'].includes(name)) {
    throw new Error(`"${name}" is the page's own part of the address`);
  }
  openingParams.delete(name);
  if (value === null || value === undefined) {
    moduleParams.delete(name);
  } else {
    moduleParams.set(name, String(value));
  }
  writeAddress('replace');
}

// The topic and view the address asks for, checked against a button list, without changing the page state. Used to
// draw the buttons before the data has arrived.
export function requestedView(buttons) {
  const wanted = readHash();
  const topics = [...new Set(buttons.map((b) => b.topic))];
  const topic = topics.includes(wanted.topic) ? wanted.topic : topics[0];
  const views = buttons.filter((b) => b.topic === topic);
  const view = views.some((b) => b.key === wanted.view) ? wanted.view : views[0].key;
  return { topic, view };
}

function readHash() {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  return { topic: params.get('topic'), view: params.get('view'), fips: params.get('county') };
}

// patch: any of {topic, view, fips}. A new topic without a view opens the topic's first view.
// options.history: 'push' (a user action, default), 'replace' (fix the address without a new entry) or 'none'.
export function setState(patch, options = {}) {
  const wanted = { ...state, ...patch };
  if (patch.topic && patch.topic !== state.topic && !patch.view) {
    wanted.view = null;
  }
  const next = cleaned(wanted);
  const changed = {
    topic: next.topic !== state.topic,
    view: next.view !== state.view,
    fips: next.fips !== state.fips,
  };
  Object.assign(state, next);
  writeAddress(options.history || 'push');
  if (changed.topic || changed.view || changed.fips) {
    listeners.forEach((listener) => listener(state, changed, options));
  }
}

function writeAddress(mode) {
  const hash = hashFor(state);
  if (mode === 'none' || hash === window.location.hash) {
    return;
  }
  const url = `${window.location.pathname}${window.location.search}${hash}`;
  if (mode === 'push') {
    window.history.pushState(null, '', url);
  } else {
    window.history.replaceState(null, '', url);
  }
}

// Reads the starting state from the address (a shared link or a reload) and follows Back and Forward.
// placeCodes: the FIPS codes the data files know (a link to any other county opens statewide).
export function initState(metaData, placeCodes) {
  meta = metaData;
  knownPlaces = new Set([statewideFips(), ...placeCodes]);
  openingParams = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  Object.assign(state, cleaned(readHash()));
  // Always show the full state in the address, so it can be copied and shared from the first moment (this also tidies
  // a pasted link that names an unknown topic, view or county), without adding a history entry.
  writeAddress('replace');
  const followAddress = () => setState(readHash(), { history: 'replace' });
  window.addEventListener('popstate', followAddress);
  window.addEventListener('hashchange', followAddress);
}
