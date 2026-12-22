// Feature modules: parts of the page that plug in through a few hooks, each in its own file in js/features/ and
// listed by name in js/features/index.js. How to write one: js/features/README.md.
// Each module is loaded on its own after the page has started: a module that fails to load or throws in a hook is
// skipped with a warning in the console, and the rest of the page (and the other modules) keep working.
import { FEATURE_MODULES } from './features/index.js';
import {
  state, setState, onStateChange, isStatewide, addressParam, setAddressParam,
} from './state.js';
import { loadJSON } from './data.js';
import { iconButton } from './icons.js';
import { closePopup } from './popup.js';
import { Card, CardGroup, addSpecCards, element } from './cards.js';
import { timeSeriesChart, COLORS, valueText } from './hydro-charts.js';
import { calendarText, monthYearText, momentText, dayText } from './time.js';
import { setPointColors } from './map-views.js';
import { setHoverText } from './map-hover.js';
import { buildMapStyle, createSecondMap } from './map-setup.js';
import { claimMap, releaseMap, mapHolder } from './exclusive.js';

const modules = []; // { name, hooks, ctx }, in the order of FEATURE_MODULES
let base = null;

// Runs one hook of one module; a failure is reported and treated as "nothing".
function run(module, hook, ...args) {
  const fn = module.hooks[hook];
  if (typeof fn !== 'function') {
    return undefined;
  }
  try {
    return fn(...args);
  } catch (error) {
    console.warn(`Feature module "${module.name}": ${hook}() failed.`, error);
    return undefined;
  }
}

// The page state as modules see it: the place is "county" (a FIPS code, or the statewide code, 29000).
function stateFor(meta) {
  return {
    get topic() { return state.topic; },
    get view() { return state.view; },
    get county() { return state.fips; },
    get statewide() { return isStatewide(); },
    statewideCode: meta.statewide_fips,
    // patch: any of { topic, view, county }. Adds a browser history entry, as a click on a button does.
    set(patch) {
      const next = {};
      if (patch.topic !== undefined) next.topic = patch.topic;
      if (patch.view !== undefined) next.view = patch.view;
      if (patch.county !== undefined) next.fips = patch.county;
      setState(next);
    },
    // The module's own part of the page link, such as compare=2012-08-21: param(name) reads it (null when absent; on
    // the first look, the value in the link the page was opened with); setParam(name, value) sets it, null removes it.
    // No history entry is added. topic, view and county are the page's own.
    param: (name) => addressParam(name),
    setParam: (name, value) => setAddressParam(name, value),
    // listener({ topic, view, county }, changed: { topic, view, county }) after every change.
    subscribe(listener) {
      onStateChange((s, changed) => listener(
        { topic: s.topic, view: s.view, county: s.fips },
        { topic: changed.topic, view: changed.view, county: changed.fips },
      ));
    },
  };
}

// What every hook gets as `ctx` (features/README.md lists each part).
function contextFor(name) {
  return {
    name,
    map: base.map,
    meta: base.meta,
    reducedMotion: base.reducedMotion,
    state: stateFor(base.meta),
    data: {
      // data/<path>, fetched once per page visit and shared with the rest of the page. Rejects when it cannot load.
      load: (path) => loadJSON(path),
      // The same, but resolves to null when the file cannot be loaded.
      optional: (path) => loadJSON(path).catch(() => null),
    },
    // Short forms: ctx.loadJSON(path) is ctx.data.load(path); ctx.currentView() is ctx.state.view.
    loadJSON: (path) => loadJSON(path),
    currentView: () => state.view,
    // Recolors points of a "points" view in place ({point id: color}), without loading its file again.
    setPointColors: (viewKey, colors) => (base.map ? setPointColors(viewKey, colors) : undefined),
    // Supplies the map tooltip's text: fn({ kind, properties }) returns { title, line } or nothing (the usual text).
    // kind: 'county', 'gage', 'well' or 'point'. setHoverText(null) gives the tooltip back.
    setHoverText: (fn) => setHoverText(name, fn),
    // For a second map (a side-by-side comparison): the page map's style, or a ready map with its symbol images.
    // (Without the page map, buildMapStyle() is null and createMap() rejects.)
    buildMapStyle: () => (base.map ? buildMapStyle() : null),
    createMap: (container, options) => (base.map ? createSecondMap(container, base.map, options)
      : Promise.reject(new Error('The page map could not be drawn.'))),
    // Taking over the map (exclusive.js): claim(stop) ends whoever holds it (the Drought Monitor playback, another
    // module) and calls this module's stop() when something else claims it later; release() gives it back.
    exclusive: {
      claim: (stop) => claimMap(name, stop),
      release: () => releaseMap(name),
      holder: () => mapHolder(),
    },
    popup: {
      // Opens the map pop-up with a page of the module's own (it never moves the map).
      open: (page) => (base.map ? base.openPopup(page) : undefined),
      close: () => closePopup(),
    },
    charts: {
      Card, CardGroup, addCards: addSpecCards, timeSeriesChart, COLORS, valueText,
      time: { calendarText, monthYearText, momentText, dayText },
    },
    // Adds a button to the map's top-right tool group (under search and "Use my location") and returns it.
    addMapControl: (control) => addMapControl(control),
    // Only meaningful inside onView: true while the module's view is the one shown.
    active: false,
  };
}

function addMapControl({ icon, label, onClick }) {
  if (!base.controls) {
    return null;
  }
  const button = iconButton(icon, label, 'map-btn shadow');
  button.dataset.feature = 'true';
  if (onClick) {
    button.addEventListener('click', (event) => onClick(event));
  }
  base.controls.append(button);
  return button;
}

// The views each module draws on (meta.view_info[key].module).
function viewsOf(name) {
  return Object.entries(base.meta.view_info || {})
    .filter(([, info]) => info && info.module === name)
    .map(([key]) => key);
}

// Tells each module when one of its views is shown or hidden.
function followViews(previous, current) {
  modules.forEach((module) => {
    const views = viewsOf(module.name);
    [previous, current].filter((key, i, keys) => key && views.includes(key) && keys.indexOf(key) === i)
      .forEach((key) => {
        module.ctx.active = key === current;
        run(module, 'onView', key, module.ctx);
      });
  });
}

// ------------------------------------------------------------------ pop-up cards
// True when the module of a view adds cards to its points' pop-ups (that pop-up is then made wide for them).
export function viewHasCards(viewKey) {
  const info = ((base && base.meta.view_info) || {})[viewKey];
  const module = info && modules.find((m) => m.name === info.module);
  return Boolean(module && typeof module.hooks.popupCards === 'function');
}

// Adds the cards every module has for a site or point pop-up, under what is already in `parent`; returns a function
// that removes them again. feature: { kind: 'gage' | 'well' | 'point', view, properties, lngLat }.
export function mountFeatureCards(parent, feature) {
  const group = new CardGroup();
  const box = element('div', 'hydro feature-cards');
  parent.append(box);
  modules.forEach((module) => {
    // One slot per module, so the cards keep the module order even when one module answers later than another.
    const slot = element('div', 'feature-slot');
    box.append(slot);
    Promise.resolve(run(module, 'popupCards', feature, module.ctx))
      .then((specs) => {
        if (group.alive && Array.isArray(specs)) addSpecCards(slot, specs, group);
      })
      .catch((error) => console.warn(`Feature module "${module.name}": popupCards() failed.`, error));
  });
  return () => group.destroy();
}

// ------------------------------------------------------------------ menu items
// The header menu items of every module: [{ label, onSelect }].
export function featureMenuItems() {
  return modules.flatMap((module) => {
    const items = run(module, 'menuItems', module.ctx);
    return Array.isArray(items)
      ? items.filter((item) => item && item.label && typeof item.onSelect === 'function')
      : [];
  });
}

// ------------------------------------------------------------------ start
async function load(name) {
  try {
    return await import(`./features/${name}.js`);
  } catch (error) {
    console.warn(`Feature module "${name}" could not be loaded.`, error);
    return null;
  }
}

// pageParts: { map (or null), meta, reducedMotion, controls (the top-right tool group, or null),
//              openPopup(page) }. Loads every module, then runs setup and mapControls of each, in list order.
export async function startFeatures(pageParts) {
  base = pageParts;
  const loaded = await Promise.all(FEATURE_MODULES.map(load));
  loaded.forEach((hooks, i) => {
    if (hooks) {
      modules.push({ name: FEATURE_MODULES[i], hooks, ctx: contextFor(FEATURE_MODULES[i]) });
    }
  });
  for (const module of modules) {
    try {
      await run(module, 'setup', module.ctx);
    } catch (error) {
      console.warn(`Feature module "${module.name}": setup() failed.`, error);
    }
    const controls = run(module, 'mapControls', module.ctx);
    if (Array.isArray(controls)) {
      controls.filter(Boolean).forEach(addMapControl);
    }
  }
  let shown = null;
  followViews(null, state.view);
  shown = state.view;
  onStateChange((s, changed) => {
    if (changed.view) {
      followViews(shown, s.view);
      shown = s.view;
    }
  });
  return modules.map((module) => module.name);
}
