// River DroughtCast (USGS streamflow drought forecasts) in the Streams view "Drought forecast":
//   - a week slider at the bottom center of the map (weeks 1 to 13) that recolors the forecast streamgages and their
//     hover line, and keeps the week in the page link (&week=4), so a shared link opens that week;
//   - a card "Streamflow drought forecast, next 13 weeks" in the pop-up of every streamgage that has a forecast (in
//     this view and in "Streamflow vs normal"): the four category bands, each week's most likely value as a dot and
//     its 90% range as a line. Pointing at, tapping or arrowing to a week shows that week's words under the chart.
//     In this view the card opens on the slider's week and follows the slider; elsewhere it opens on week 1.
// Every word comes from the daily job (data/dcast/sites.json, written by pipeline/features/f_droughtcast.py); this
// module only picks the week and draws. Nothing here moves the map or animates.
import { refreshScrub } from '../chart-scrub.js';

const VIEW = 'dcast';
const PARAM = 'week';
const SVG_NS = 'http://www.w3.org/2000/svg';
const NAVY = '#1E3A62';
const INK = '#1F2F45';
const INK2 = '#4C5868';
// The forecast charts' four bands, driest at the bottom, each the same height so the three drought bands are easy to
// tell apart. (Also used by the bottom chart of a county, js/dock/dcast.js.)
export const BANDS = [[0, 5, 'extreme'], [5, 10, 'severe'], [10, 20, 'moderate'], [20, 60, 'none']];
const TICK_WEEKS = [1, 4, 8, 13];

let forecast = null; // data/dcast/sites.json
let week = 1; // the week the slider shows
let control = null;
let range = null;
let label = null;
const openCards = new Set(); // the cards on screen, so they follow the slider: { node, pick(week) }

function weekCount() {
  return forecast.weeks.length;
}

function siteOf(siteNo) {
  return forecast && forecast.sites[siteNo] ? forecast.sites[siteNo] : null;
}

function classColor(key) {
  return key ? forecast.classes[key].color : forecast.missing_color;
}

// A week number from the page link, or null when it has none or it is not 1 to 13.
function weekFromLink(ctx) {
  const n = Number(ctx.state.param(PARAM));
  return Number.isInteger(n) && n >= 1 && n <= weekCount() ? n : null;
}

// Where a percentile sits on the bands, from 0 (bottom) to 4 (top): its band, then its place inside that band. Values
// above 60 sit at the top, because USGS trained its model on low flows only and a higher forecast means just "no
// streamflow drought".
export function bandPlace(percentile) {
  const value = Math.min(Math.max(percentile, 0), 60);
  const index = BANDS.findIndex(([, high]) => value < high || high === 60);
  const [low, high] = BANDS[index];
  return index + (value - low) / (high - low);
}

// ------------------------------------------------------------------ the week shown on the map
// The color of every forecast streamgage for week n.
function colorsFor(n) {
  const colors = {};
  Object.entries(forecast.sites).forEach(([siteNo, site]) => {
    colors[siteNo] = classColor(site.cls[n - 1]);
  });
  return colors;
}

function showWeek(n, ctx) {
  week = n;
  const info = forecast.weeks[n - 1];
  range.value = String(n);
  range.setAttribute('aria-valuetext', info.slider_text);
  label.textContent = info.slider_label;
  ctx.setPointColors(VIEW, colorsFor(n));
  ctx.state.setParam(PARAM, n);
  refreshScrub();   // the box around this week in the bottom chart
  openCards.forEach((card) => {
    if (card.node.isConnected) {
      card.pick(n);
    } else {
      openCards.delete(card);
    }
  });
}

// The tooltip of a forecast streamgage: its name and the forecast of the slider's week.
function hoverText(ctx) {
  return ({ kind, properties }) => {
    const site = kind === 'point' && ctx.currentView() === VIEW ? siteOf(properties.id) : null;
    return site ? { title: properties.name, line: site.week_lines[week - 1][0] } : null;
  };
}

function buildSlider(ctx) {
  control = document.createElement('div');
  control.className = 'dcast-week map-ui shadow';
  control.setAttribute('role', 'group');
  control.setAttribute('aria-label', 'Streamflow drought forecast week');
  control.hidden = true;
  range = document.createElement('input');
  range.type = 'range';
  range.className = 'dcast-week-range';
  range.min = '1';
  range.max = String(weekCount());
  range.step = '1';
  range.setAttribute('aria-label', 'Forecast week');
  range.addEventListener('input', () => showWeek(Number(range.value), ctx));
  label = document.createElement('div');
  label.className = 'dcast-week-label';
  control.append(range, label);
  ctx.map.getContainer().parentElement.append(control);
}

// The stylesheet of this module, next to it in js/features/.
function addStyles() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./droughtcast.css', import.meta.url).href;
  document.head.append(link);
}

// ------------------------------------------------------------------ hooks
export async function setup(ctx) {
  forecast = await ctx.data.optional('dcast/sites.json');
  if (!forecast || !forecast.weeks || !forecast.weeks.length || !Object.keys(forecast.sites || {}).length) {
    forecast = null; // no forecast today: no slider and no cards (the rail says why)
    return;
  }
  addStyles();
  if (ctx.currentView() === VIEW) {
    week = weekFromLink(ctx) || 1;
  } else {
    ctx.state.setParam(PARAM, null); // a link to another view that carries a week: the week belongs to this view
  }
  if (ctx.map) {
    buildSlider(ctx);
  }
  // A link whose week was changed by hand while this view is open: show that week, or put a valid week back.
  window.addEventListener('hashchange', () => {
    if (!control || ctx.currentView() !== VIEW) {
      return;
    }
    const asked = weekFromLink(ctx);
    if (asked !== week) {
      showWeek(asked || week, ctx);
    }
  });
}

export function onView(viewKey, ctx) {
  if (!forecast || !control) {
    ctx.state.setParam(PARAM, null);
    return;
  }
  control.hidden = !ctx.active;
  if (ctx.active) {
    ctx.setHoverText(hoverText(ctx));
    showWeek(weekFromLink(ctx) || week, ctx);
  } else {
    ctx.setHoverText(null);
    ctx.state.setParam(PARAM, null); // the week belongs to this view only
  }
}

export function popupCards(feature, ctx) {
  if (!forecast) {
    return [];
  }
  const isGage = feature.kind === 'gage';
  const isOwnPoint = feature.kind === 'point' && feature.view === VIEW;
  let site = null;
  if (isGage) {
    site = siteOf(feature.properties.site_no);
  } else if (isOwnPoint) {
    site = siteOf(feature.properties.id); // the view's points have the site number as their id
  }
  if (!site) {
    return []; // a streamgage USGS does not forecast
  }
  // On the view's own points, the pop-up lines above already say when it was issued and what was observed.
  return [{
    title: forecast.card_title,
    subtitle: isGage ? forecast.issued_line : undefined,
    key: forecast.card_key,
    notes: isGage ? [site.observed_line] : [],
    render: () => cardBody(site, isOwnPoint),
  }];
}

// ------------------------------------------------------------------ the pop-up card
function svgElement(name, attributes) {
  const el = document.createElementNS(SVG_NS, name);
  Object.entries(attributes).forEach(([key, value]) => el.setAttribute(key, String(value)));
  return el;
}

function svgText(text, attributes) {
  const el = svgElement('text', { 'font-size': 10, fill: INK2, ...attributes });
  el.textContent = text;
  return el;
}

// The chart and the lines of the picked week. The chart is one focusable control (Left/Right, Home/End pick a week);
// pointing at or tapping a week's column picks it too. followSlider: the card is on a point of this view, so it opens
// on the slider's week and follows the slider.
function cardBody(site, followSlider) {
  const n = weekCount();
  const width = 300;
  const height = 116;
  const left = 58;   // room for the names of the bands
  const right = 6;
  const top = 4;
  const bottom = 16;
  const bandHeight = (height - top - bottom) / BANDS.length;
  const column = (width - left - right) / n;
  const xOf = (i) => left + column * (i + 0.5);

  const yOf = (percentile) => height - bottom - bandHeight * bandPlace(percentile);

  const box = document.createElement('div');
  box.className = 'dcast-card';
  const svg = svgElement('svg', { viewBox: `0 0 ${width} ${height}`, class: 'dcast-chart', tabindex: 0,
    role: 'slider', 'aria-valuemin': 1, 'aria-valuemax': n, 'aria-label': forecast.card_title });

  BANDS.forEach(([, , key], index) => {
    const y = height - bottom - bandHeight * (index + 1);
    svg.append(svgElement('rect', { x: left, y, width: width - left - right, height: bandHeight,
      fill: forecast.classes[key].color, 'fill-opacity': key === 'none' ? 0.35 : 0.5 }));
    svg.append(svgText(forecast.classes[key].short, { x: left - 4, y: y + bandHeight / 2 + 3.5, 'text-anchor': 'end' }));
  });
  const marker = svgElement('rect', { y: top - 2, width: column, height: height - top - bottom + 4, fill: 'none',
    stroke: NAVY, 'stroke-width': 1.5, rx: 2 });
  svg.append(marker);

  site.pd.forEach((value, i) => {
    if (site.lo[i] !== null && site.hi[i] !== null) {
      svg.append(svgElement('line', { x1: xOf(i), x2: xOf(i), y1: yOf(site.lo[i]), y2: yOf(site.hi[i]), stroke: INK,
        'stroke-width': 1.3 }));
    }
    if (value !== null) {
      svg.append(svgElement('circle', { cx: xOf(i), cy: yOf(value), r: 4, fill: classColor(site.cls[i]), stroke: NAVY,
        'stroke-width': 1 }));
    }
    if (TICK_WEEKS.includes(i + 1)) {
      const anchor = i === 0 ? 'start' : (i === n - 1 ? 'end' : 'middle');
      const x = i === 0 ? left : (i === n - 1 ? width - right : xOf(i));
      svg.append(svgText(forecast.weeks[i].day, { x, y: height - 3, 'text-anchor': anchor }));
    }
  });

  const detail = document.createElement('div');
  detail.className = 'dcast-detail';
  detail.setAttribute('aria-live', 'polite');

  let picked = 1;
  function pick(w) {
    picked = w;
    marker.setAttribute('x', String(left + column * (w - 1)));
    const lines = site.week_lines[w - 1];
    detail.replaceChildren(...lines.map((line) => {
      const div = document.createElement('div');
      div.textContent = line;
      return div;
    }));
    svg.setAttribute('aria-valuenow', String(w));
    svg.setAttribute('aria-valuetext', lines.join('. '));
  }

  // A clear column over each week picks it by pointing or tapping (drawn last, so it is on top).
  site.pd.forEach((value, i) => {
    const hit = svgElement('rect', { x: left + column * i, y: 0, width: column, height, fill: 'transparent',
      class: 'dcast-hit' });
    hit.addEventListener('pointerenter', () => pick(i + 1));
    hit.addEventListener('click', () => pick(i + 1));
    svg.append(hit);
  });
  svg.addEventListener('keydown', (event) => {
    const next = { ArrowLeft: picked - 1, ArrowDown: picked - 1, ArrowRight: picked + 1, ArrowUp: picked + 1,
      Home: 1, End: n }[event.key];
    if (next !== undefined) {
      event.preventDefault(); // also keeps the page's Left/Right (next map view) for the chart's own use
      pick(Math.min(n, Math.max(1, next)));
    }
  });

  pick(followSlider ? week : 1);
  box.append(svg, detail);
  if (followSlider) {
    openCards.add({ node: box, pick });
  }
  return box;
}
