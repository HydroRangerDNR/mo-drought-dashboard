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
// { empty } for a sentence in place of a chart, null when the module has no chart for the view.
export function buildDockChart(loaded, place) {
  const spec = loaded.module.build(place, loaded.data);
  if (!spec || !spec.config) {
    return spec;
  }
  const { config } = spec;
  if (!place.print) {
    linkToMap(config, spec);
    config.options.plugins.tooltip = { ...config.options.plugins.tooltip, enabled: false, external: showTip };
  }
  config.plugins = [...(config.plugins || []), mapMark(spec)];
  return spec;
}

// Gets a view's module and files into the browser's memory ahead of time.
export async function preloadDockCharts(place) {
  for (const view of Object.keys(DOCK_CHARTS)) {
    await loadDockChart({ ...place, view }).catch(() => null);
  }
}

// ------------------------------------------------------------------ the link to the map
function placeOf(spec, elements) {
  return spec.placeOf && elements.length ? spec.placeOf(elements[0]) || null : null;
}

function linkToMap(config, spec) {
  if (!spec.placeOf) {
    return;
  }
  let pointed = null;
  config.options.onHover = (event, elements, chart) => {
    const place = event.type === 'mouseout' ? null : placeOf(spec, elements);
    chart.canvas.style.cursor = place ? 'pointer' : '';
    if (!samePlace(place, pointed)) {
      pointed = place;
      pointAtMap(place);
    }
  };
  config.options.onClick = (event, elements) => openOnMap(placeOf(spec, elements));
}

// The bar or dot of the place the pointer is on in the map, outlined in the chart. chart.$mapPlace is set by
// chart-panel.js; spec.elementsOf(place) says which elements stand for it: [{ datasetIndex, index }].
function mapMark(spec) {
  return {
    id: 'mapMark',
    afterDatasetsDraw(chart) {
      const place = chart.$mapPlace;
      const found = place && spec.elementsOf ? spec.elementsOf(place) || [] : [];
      const { ctx, chartArea: { top, bottom } } = chart;
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2;
      found.forEach(({ datasetIndex, index }) => {
        const mark = chart.getDatasetMeta(datasetIndex).data[index];
        if (!mark) {
          return;
        }
        ctx.beginPath();
        if (mark.width !== undefined) {   // a bar: its whole column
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

function tipBox() {
  if (!tip) {
    tip = document.createElement('div');
    tip.className = 'dock-tip';
    tip.setAttribute('aria-hidden', 'true');   // the chart's description and the cards say it in words
    tip.hidden = true;
    document.body.append(tip);
  }
  return tip;
}

export function hideTip() {
  if (tip) {
    tip.hidden = true;
  }
}

function showTip({ chart, tooltip }) {
  const box = tipBox();
  if (!tooltip.opacity || !tooltip.body) {
    box.hidden = true;
    return;
  }
  const title = document.createElement('b');
  title.textContent = tooltip.title.join(' ');
  const lines = tooltip.body.flatMap((b) => b.lines).concat(tooltip.footer || []).filter(Boolean).map((line) => {
    const div = document.createElement('div');
    div.textContent = line;
    return div;
  });
  box.replaceChildren(...(title.textContent ? [title] : []), ...lines);
  box.hidden = false;
  const canvas = chart.canvas.getBoundingClientRect();
  const x = canvas.left + tooltip.caretX;
  const y = canvas.top + Math.max(chart.chartArea.top, Math.min(tooltip.caretY, chart.chartArea.bottom));
  const left = Math.min(Math.max(8, x - box.offsetWidth / 2), window.innerWidth - box.offsetWidth - 8);
  box.style.left = `${left}px`;
  box.style.top = `${Math.max(8, y - box.offsetHeight - 14)}px`;
}
