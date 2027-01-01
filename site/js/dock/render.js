// Loads and builds the view charts of the bottom dock (one module per view, index.js), and gives each the parts they
// all share: the tooltip above the dock, the link to the map, and the outline of the place pointed at on the map.
// It knows nothing of the page's state, so the chart lab (tests/dock_lab.py) draws the charts with it too.
import { loadJSON, isConnectionError } from '../data.js';
import { pointAtMap, openOnMap, samePlace } from '../map-link.js';
import { DOCK_CHARTS } from './index.js';
import { NAVY } from './tools.js';

const modules = new Map(); // module name -> promise of the module

export function hasDockChart(view) {
  return Object.hasOwn(DOCK_CHARTS, view);
}

function moduleOf(view) {
  const name = DOCK_CHARTS[view];
  if (!modules.has(name)) {
    const loading = import(`./${name}.js`);
    loading.catch(() => modules.delete(name));   // tried again the next time the view opens
    modules.set(name, loading);
  }
  return modules.get(name);
}

function filesOf(module, place) {
  return typeof module.files === 'function' ? module.files(place) : module.files || [];
}

// Everything a view's chart needs, ready to build: { module, data (one per file, null when missing), offline }.
export async function loadDockChart(place) {
  const module = await moduleOf(place.view);
  let offline = false;
  const data = await Promise.all(filesOf(module, place).map((path) => loadJSON(path).catch((error) => {
    offline = offline || isConnectionError(error);
    console.warn(`data/${path} could not be loaded for the ${place.view} chart.`, error);
    return null;
  })));
  return { module, data, offline };
}

// The chart of a place: what build() of its module returns (README.md), with the shared parts added to its config.
// { empty } for a sentence in place of a chart.
export function buildDockChart(loaded, place) {
  const spec = loaded.module.build(place, loaded.data);
  if (!spec || !spec.config) {
    return spec;
  }
  const { config } = spec;
  config.plugins = [...(config.plugins || [])];
  if (!place.print) {
    picked = place.fips;
    config.plugins.push(noteTouch, mapMark(spec));
    linkToMap(config, spec);
    config.options.plugins.tooltip = { ...config.options.plugins.tooltip, enabled: false, external: showTip };
  }
  return spec;
}

// Gets a view's module and files into the browser's memory ahead of time.
export async function preloadDockCharts(place) {
  for (const view of Object.keys(DOCK_CHARTS)) {
    await loadDockChart({ ...place, view }).catch(() => null);
  }
}

// ------------------------------------------------------------------ the link to the map
const TAP_MS = 700;       // mouse events this soon after a touch on the chart are that touch's own
const TAP_PX = 24;        // a second tap this near the first one means the same place (a finger is wider than a bar)
let picked = null;        // the FIPS code of the place the chart on screen is for
let pointed = null;       // the place the chart has lit up on the map, or null
let touchedAt = -Infinity; // when the chart was last touched (an event's own time)
let byTouch = false;      // the event being handled is a touch, or a mouse event the browser made up from one
let touch = null;         // the last touch on a linked chart: { place, x, y, before (the touch before it, or null) }

function placeOf(spec, elements) {
  return spec.placeOf && elements.length ? spec.placeOf(elements[0]) || null : null;
}

function pointAt(place) {
  if (!samePlace(place, pointed)) {
    pointed = place;
    pointAtMap(place);
  }
}

// Pointing lights the place up on the map and a click opens it. A finger cannot point first, and columns can be 3 px
// wide, so on a touch screen the first tap points (the tooltip says what it is) and a second tap there opens it.
function linkToMap(config, spec) {
  if (!spec.placeOf) {
    return;
  }
  config.options.onHover = (event, elements, chart) => {
    const place = placeOf(spec, elements);
    const kind = event.native ? event.native.type : '';
    if (kind.startsWith('touch')) {
      const before = kind === 'touchstart' ? touch : touch && touch.before;
      touch = { place, x: event.x, y: event.y, before: before && { ...before, before: null } };
    }
    chart.canvas.style.cursor = place ? 'pointer' : '';
    pointAt(place);
  };
  // Chart.js calls onHover inside the plot only, so the pointer's leaving is heard here.
  config.plugins.push({
    id: 'mapLink',
    afterEvent(chart, { event }) {
      if (event.type === 'mouseout') {
        chart.canvas.style.cursor = '';
        pointAt(null);
      }
    },
  });
  config.options.onClick = (event, elements) => {
    if (!byTouch) {
      openOnMap(placeOf(spec, elements));
      return;
    }
    const first = touch && touch.before;
    if (first && first.place && Math.hypot(event.x - first.x, event.y - first.y) <= TAP_PX) {
      openOnMap(first.place);
    }
  };
}

// Tells touches from the mouse. After a tap browsers may report a mouse that leaves the chart at once, which would take
// the tap's tooltip away: that event is dropped.
const noteTouch = {
  id: 'noteTouch',
  beforeEvent(chart, { event }) {
    const { type, timeStamp } = event.native || {};
    if (type && type.startsWith('touch')) {
      touchedAt = timeStamp;
    }
    byTouch = timeStamp - touchedAt < TAP_MS;
    return !(byTouch && event.type === 'mouseout');
  },
};

// The chart is going away, or the reader has turned to something else: its tooltip goes, and what it lit up on the map.
export function letGo() {
  hideTip();
  pointAt(null);
  touch = null;
}

// The bar or dot of the place the pointer is on in the map, outlined in the chart. chart.$mapPlace is set by
// chart-panel.js; spec.elementsOf(place) says which elements stand for it: [{ datasetIndex, index }].
function mapMark(spec) {
  return {
    id: 'mapMark',
    afterDatasetsDraw(chart) {
      const place = chart.$mapPlace;
      const found = place && spec.elementsOf ? spec.elementsOf(place) || [] : [];
      const { ctx, chartArea: { left, right, top, bottom } } = chart;
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2;
      found.forEach(({ datasetIndex, index }) => {
        const mark = chart.getDatasetMeta(datasetIndex).data[index];
        if (!mark) {
          return;
        }
        ctx.beginPath();
        if (mark.horizontal) {            // a bar along the chart: its whole row
          const half = Math.max(3, mark.height / 2 + 1);
          ctx.rect(left, mark.y - half, right - left, 2 * half);
        } else if (mark.width !== undefined) {   // a bar: its whole column
          const half = Math.max(3, mark.width / 2 + 1);
          ctx.rect(mark.x - half, top, 2 * half, bottom - top);
        } else {                          // a dot
          ctx.arc(mark.x, mark.y, (mark.options.radius || 3) + 4, 0, 2 * Math.PI);
        }
        ctx.stroke();
      });
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ the tooltip
// The dock is low, so the charts' tooltip is an element above the bar or dot that may lie over the map, not a drawing
// inside the chart. It shows the title and lines the chart's own tooltip callbacks give.
let tip = null;
let tipChart = null;      // the chart the tooltip is about

function tipBox() {
  if (!tip) {
    tip = document.createElement('div');
    tip.className = 'dock-tip';
    tip.setAttribute('aria-hidden', 'true');   // the chart's description and the cards say it in words
    tip.hidden = true;
    document.body.append(tip);
    followLeaving();
  }
  return tip;
}

function hideTip() {
  if (tip) {
    tip.hidden = true;
  }
}

// A mouse that leaves the chart takes the tooltip away (Chart.js hears it go). A finger leaves nothing to hear, so a
// tap anywhere else does the same; so do Esc, and a page that scrolls or changes size under the tooltip.
function followLeaving() {
  const leave = () => {
    if (!tip.hidden) {
      letGo();
    }
  };
  document.addEventListener('pointerdown', (event) => {
    if (!tipChart || event.target !== tipChart.canvas) {
      leave();
    }
  }, true);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      leave();
    }
  }, true);
  window.addEventListener('scroll', leave, { passive: true });
  window.addEventListener('resize', leave);
}

// What a second tap on a touch screen will do (linkToMap; openPlace in map-select.js).
function secondTapWords({ fips }) {
  if (!fips) {
    return 'Tap again for more about it';
  }
  return fips === picked ? 'Tap again for all of Missouri' : 'Tap again to pick this county';
}

function showTip({ chart, tooltip }) {
  const box = tipBox();
  if (!tooltip.opacity || !tooltip.body) {
    box.hidden = true;
    return;
  }
  tipChart = chart;
  const title = document.createElement('b');
  title.textContent = tooltip.title.join(' ');
  const lines = tooltip.body.flatMap((b) => b.lines).concat(tooltip.footer || []).filter(Boolean).map((line) => {
    const div = document.createElement('div');
    div.textContent = line;
    return div;
  });
  if (pointed && byTouch) {
    const hint = document.createElement('div');
    hint.className = 'dock-tip-hint';
    hint.textContent = secondTapWords(pointed);
    lines.push(hint);
  }
  box.replaceChildren(...(title.textContent ? [title] : []), ...lines);
  box.hidden = false;
  box.style.left = '0';   // measured at its full width, not squeezed against the window's edge by its last place
  const canvas = chart.canvas.getBoundingClientRect();
  const x = canvas.left + tooltip.caretX;
  const y = canvas.top + Math.max(chart.chartArea.top, Math.min(tooltip.caretY, chart.chartArea.bottom));
  const left = Math.min(Math.max(8, x - box.offsetWidth / 2), window.innerWidth - box.offsetWidth - 8);
  box.style.left = `${left}px`;
  box.style.top = `${Math.max(8, y - box.offsetHeight - 14)}px`;
}
