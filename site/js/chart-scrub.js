// Dragging along the chart changes the map, on the map views whose map can show another week: the Drought Monitor
// (the last 12 months, playback.js) and the streamflow drought forecast (weeks 1 to 13, features/droughtcast.js). On
// those views a handle (an outlined box with a grip on top, as in the approved 1A v4 design) marks the week the map
// shows, and pressing or dragging anywhere on the chart moves it. On every other view there is no handle: the chart is
// for reading, and pointing at it shows the tooltip.
//
// A view's "scrubber" says how many weeks it has, which one the map shows, and how to show another. Its weeks must be
// the chart's periods, in order (the daily job writes dm_weekly.json and the Drought chart for the same 52 weeks, and
// the forecast chart for the same 13 weeks as dcast/sites.json); when the counts differ the chart gets no handle rather
// than a handle on the wrong week. The 30-day rain map has no past maps in the site's data, so it has no scrubber.
import { state } from './state.js';

const scrubbers = new Map();   // view key -> { count(), selected(), select(index), chartDrawn() (optional) }
let chart = null;              // the Chart.js chart shown now (chart-panel.js)
let dragging = false;
let pressedAt = 0;             // where the press began, client px
let moved = false;             // whether it has moved far enough to be a drag, not a click

const INK = '#1F2F45';
const BOX_LINE = 2.5;          // the handle's outline, px
const KNOB_W = 20;
const KNOB_H = 8;
const DRAG_PX = 4;
const THIN_ABOVE = 100;        // with more periods than this the handle is a thin bar, not a box around one period

export function setChartScrubber(view, scrubber) {
  scrubbers.set(view, scrubber);
  refreshScrub();
}

// The current view's scrubber when its weeks line up with the chart's, else null.
function scrubberNow() {
  const scrubber = scrubbers.get(state.view);
  if (!scrubber || !chart || !chart.data.datasets.length) {
    return null;
  }
  const count = scrubber.count();
  return count > 0 && count === chart.data.datasets[0].data.length ? scrubber : null;
}

// Redraws the handle after the map's week changed some other way (play, the range input, a link).
export function refreshScrub() {
  if (chart) {
    chart.draw();
  }
  markCanvas();
}

// The canvas takes the pointer for dragging only where dragging does something; elsewhere a finger still scrolls.
function markCanvas() {
  const canvas = document.getElementById('chart');
  if (!canvas) {
    return;
  }
  const on = Boolean(scrubberNow());
  canvas.classList.toggle('scrubbable', on);
  canvas.style.cursor = on ? 'ew-resize' : '';
  canvas.style.touchAction = on ? 'none' : '';
}

// The period whose middle is nearest the pointer.
function indexAt(clientX) {
  const box = chart.canvas.getBoundingClientRect();
  const value = chart.scales.x.getValueForPixel(clientX - box.left);
  const points = chart.data.datasets[0].data;
  let best = 0;
  points.forEach((p, i) => {
    if (Math.abs(p.x - value) < Math.abs(points[best].x - value)) {
      best = i;
    }
  });
  return best;
}

function moveTo(event) {
  const scrubber = scrubberNow();
  if (!scrubber) {
    return;
  }
  const i = indexAt(event.clientX);
  if (i !== scrubber.selected()) {
    scrubber.select(i);
  }
}

function onPointerDown(event) {
  if (!scrubberNow() || event.button > 0) {
    return;
  }
  event.preventDefault();
  dragging = true;
  pressedAt = event.clientX;
  moved = false;
  event.currentTarget.setPointerCapture(event.pointerId);
  moveTo(event);
}

function onPointerMove(event) {
  if (dragging) {
    moved = moved || Math.abs(event.clientX - pressedAt) >= DRAG_PX;
    moveTo(event);
  }
}

// The browser sends a click where a drag ends. A chart whose dots open a place on the map (js/dock/render.js) would open
// whatever dot lies there, so that one click goes no further.
function dropNextClick() {
  const stop = (event) => event.stopPropagation();
  window.addEventListener('click', stop, { capture: true, once: true });
  setTimeout(() => window.removeEventListener('click', stop, true), 50);
}

function onPointerUp(event) {
  if (dragging && moved) {
    dropNextClick();
  }
  dragging = false;
  if (event.currentTarget.hasPointerCapture(event.pointerId)) {
    event.currentTarget.releasePointerCapture(event.pointerId);
  }
}

// chart-panel.js calls this each time it draws a new chart (null when it shows no chart).
export function attachScrub(newChart) {
  chart = newChart;
  const canvas = document.getElementById('chart');
  if (canvas && !canvas.dataset.scrub) {
    canvas.dataset.scrub = 'on';
    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
  }
  // The view's own words may come from the chart's data (playback.js: a county's share that week).
  const scrubber = scrubberNow();
  if (scrubber && scrubber.chartDrawn) {
    scrubber.chartDrawn();
  }
  markCanvas();
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

// The Chart.js plugin that draws the handle, on top of the bars or lines.
export const scrubHandle = {
  id: 'scrubHandle',
  afterDatasetsDraw(c) {
    const scrubber = scrubberNow();
    if (!scrubber || c !== chart) {
      return;
    }
    const points = c.data.datasets[0].data;
    const i = Math.min(points.length - 1, Math.max(0, scrubber.selected()));
    const scale = c.scales.x;
    const middle = scale.getPixelForValue(points[i].x);
    const next = points[i + 1] || points[i - 1];
    const half = next ? Math.abs(scale.getPixelForValue(next.x) - middle) / 2 : 6;
    const { top, bottom } = c.chartArea;
    const g = c.ctx;
    g.save();
    g.strokeStyle = INK;
    g.fillStyle = INK;
    if (points.length > THIN_ABOVE) {
      g.fillRect(Math.round(middle) - 1.5, top - 4, 3, bottom - top + 4);
    } else {
      g.lineWidth = BOX_LINE;
      roundRect(g, middle - half - 2, top - 4, 2 * half + 4, bottom - top + 5, 4);
      g.stroke();
    }
    // The grip stays whole on the canvas at the first and last week.
    const knob = Math.min(Math.max(middle, KNOB_W / 2 + 1), c.width - KNOB_W / 2 - 1);
    roundRect(g, knob - KNOB_W / 2, top - 4 - KNOB_H, KNOB_W, KNOB_H, KNOB_H / 2);
    g.fill();
    g.restore();
  },
};

// ------------------------------------------------------------------ the streamflow drought forecast
// features/droughtcast.js owns the forecast week and its own slider (.dcast-week-range); the chart drives that slider
// as a reader would, so the module, its pop-up cards and the page link (&week=) all follow.
function forecastRange() {
  const range = document.querySelector('.dcast-week-range');
  return range && range.isConnected ? range : null;
}

setChartScrubber('dcast', {
  count: () => (forecastRange() ? Number(forecastRange().max) : 0),
  selected: () => Number(forecastRange().value) - 1,
  select(i) {
    const range = forecastRange();
    range.value = String(i + 1);
    range.dispatchEvent(new Event('input', { bubbles: true }));
    refreshScrub();
  },
});

// The forecast slider moved by itself (dragged, or a link's &week=): move the handle too.
document.addEventListener('input', (event) => {
  if (event.target.classList && event.target.classList.contains('dcast-week-range')) {
    refreshScrub();
  }
});
window.addEventListener('hashchange', refreshScrub);
