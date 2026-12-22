// The hydrographs under a streamgage's or well's pop-up text, all stacked and visible (the pop-up scrolls when they
// are taller than the map). Each chart sits in a card with a title, a line with units and dates, a one-line key when
// there is more than one series, and a gray placeholder while its data loads. A source that fails or has no data puts
// a plain sentence in its card instead: never an empty box, never "NaN". "Expand" shows the same charts larger in a
// window.
//   Streamgage: streamflow and gage height of the last 7 days (live from USGS), daily streamflow of the last 12 months
//   compared with normal (data/hydro/<site_no>.json), and the National Weather Service river forecast when the gage has
//   one (nws_lid).
//   Well: daily water level of the last 12 months compared with normal, and the weekly level of the whole long-term
//   record (about 10 years).
import { loadLive, loadDaily, loadForecast, HydroError } from './hydro-data.js';
import {
  liveChart, dailyFlowChart, wellDailyChart, wellLongtermChart, forecastChart, COLORS, FLOOD_NAMES, valueText,
} from './hydro-charts.js';
import { momentText, dayText, calendarText, monthYearText, dayOf } from './time.js';
import { iconButton } from './icons.js';
import { trapTab } from './dialogs.js';

const UNKNOWN_FAILURE = 'This chart could not be drawn right now. Try again later.';

// ------------------------------------------------------------------ one card
function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

// A key entry: a short line, dashed line or shaded box in the series' color, then its name.
function keyItem({ mark, color, text }) {
  const item = element('span', 'hydro-key-item');
  const sample = element('span', `hydro-key-${mark}`);
  sample.style.setProperty('--key-color', color);
  item.append(sample, text);
  return item;
}

class Card {
  constructor(parent, title, charts) {
    this.charts = charts;
    this.el = element('section', 'hydro-card');
    this.title = element('h3', 'hydro-title', title);
    this.sub = element('p', 'hydro-sub');
    this.key = element('p', 'hydro-key');
    this.plot = element('div', 'hydro-plot is-loading');
    this.plot.setAttribute('aria-busy', 'true');
    this.sub.hidden = true;
    this.key.hidden = true;
    this.el.append(this.title, this.sub, this.key, this.plot);
    parent.append(this.el);
  }

  setTitle(text) {
    this.title.textContent = text;
  }

  setSub(text) {
    this.sub.textContent = text;
    this.sub.hidden = !text;
  }

  setKey(items) {
    this.key.replaceChildren(...items.map(keyItem));
    this.key.hidden = items.length < 2;
  }

  note(text) {
    this.el.append(element('p', 'hydro-note', text));
  }

  chart(config, label) {
    const canvas = element('canvas');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', label);
    this.plot.classList.remove('is-loading');
    this.plot.removeAttribute('aria-busy');
    this.plot.replaceChildren(canvas);
    this.charts.push(new window.Chart(canvas, config));
  }

  message(text) {
    this.plot.classList.remove('is-loading');
    this.plot.removeAttribute('aria-busy');
    this.plot.classList.add('is-message');
    this.plot.replaceChildren(element('p', 'hydro-msg', text));
  }

  // A card that only says something (for example, that gage height is not measured here): title and sentence.
  sentence(text) {
    this.plot.remove();
    this.sub.remove();
    this.key.remove();
    this.el.classList.add('is-sentence');
    this.el.append(element('p', 'hydro-msg', text));
  }
}

function failText(error) {
  return error instanceof HydroError ? error.message : UNKNOWN_FAILURE;
}

// ------------------------------------------------------------------ streamgage
function interval(points) {
  const gaps = points.slice(1).map(([t], i) => t - points[i][0]).sort((a, b) => a - b);
  const minutes = Math.round((gaps[Math.floor(gaps.length / 2)] || 0) / 60000);
  if (!minutes) return '';
  return minutes === 60 ? ', every hour' : `, every ${minutes} minutes`;
}

function showLive(card, points, what, unitWords, unitTitle) {
  const first = points[0][0];
  const last = points[points.length - 1];
  card.setSub(`${unitTitle}${interval(points)}, ${dayText(first)} to ${dayText(last[0])}`);
  card.chart(liveChart(points, unitWords),
    `${what}, last 7 days. Latest ${valueText(last[1])} ${unitWords} on ${momentText(last[0])}.`);
}

function gageLive(box, props, charts, alive) {
  const flowCard = new Card(box, 'Streamflow, last 7 days', charts);
  const stageCard = new Card(box, 'Gage height, last 7 days', charts);
  loadLive(props.site_no).then(({ flow, stage }) => {
    if (!alive()) return;
    if (!flow.length && !stage.length) {
      flowCard.message('USGS reported no streamflow or gage height readings for this site in the last 7 days.');
      stageCard.el.remove();
      return;
    }
    if (flow.length) {
      showLive(flowCard, flow, 'Streamflow', 'cubic feet per second', 'Cubic feet per second');
    } else {
      flowCard.sentence('Streamflow is not measured at this site.');
    }
    if (stage.length) {
      showLive(stageCard, stage, 'Gage height', 'feet', 'Feet');
    } else {
      stageCard.sentence('Gage height is not measured at this site.');
    }
  }).catch((error) => {
    if (!alive()) return;
    flowCard.message(failText(error));
    stageCard.message(failText(error));
  });
}

function recordDates(daily, stepDays = 1) {
  const n = (daily.values || []).length;
  return `${calendarText(dayOf(daily.start, 0))} to ${calendarText(dayOf(daily.start, Math.max(0, n - 1), stepDays))}`;
}

const NORMAL_KEY = [
  { mark: 'band', color: COLORS.normal, text: 'Normal range (25th-75th percentile)' },
  { mark: 'dash', color: COLORS.median, text: 'Median for the date' },
];

function gageDaily(box, props, charts, alive) {
  const card = new Card(box, 'Daily streamflow, last 12 months, compared with normal for each date', charts);
  loadDaily(props.site_no).then((record) => {
    if (!alive()) return;
    const made = record.daily ? dailyFlowChart(record.daily) : null;
    if (!made) {
      card.message('No daily record is available for this site yet.');
      return;
    }
    card.setSub(`Cubic feet per second (log scale), ${recordDates(record.daily)}`);
    card.setKey([
      { mark: 'line', color: COLORS.line, text: 'Daily flow' },
      ...(made.hasBands ? [NORMAL_KEY[0]] : []),
      ...(made.hasWide ? [{ mark: 'band', color: COLORS.wide, text: '10th-90th percentile' }] : []),
      ...(made.hasBands ? [NORMAL_KEY[1]] : []),
    ]);
    card.chart(made.config, 'Daily streamflow, last 12 months, with the normal range for each date.');
    if (!made.hasBands) {
      card.note('Too little record to show a normal range.');
    }
  }).catch((error) => {
    if (alive()) card.message(failText(error));
  });
}

// Observed stages of the last 7 days and the forecast, when the forecast still reaches into the future.
function recentStages(stages) {
  const now = Date.now();
  const observed = stages.observed.filter(([t]) => t >= now - 7 * 24 * 3600 * 1000);
  const current = stages.forecast.length && stages.forecast[stages.forecast.length - 1][0] > now;
  return { observed, forecast: current ? stages.forecast : [], current };
}

function gageForecast(box, props, charts, alive) {
  const card = new Card(box, 'NWS river forecast (stage)', charts);
  Promise.allSettled([loadForecast(props.nws_lid), loadDaily(props.site_no)]).then(([answer, record]) => {
    if (!alive()) return;
    if (answer.status === 'rejected') {
      card.message(failText(answer.reason));
      return;
    }
    const stages = recentStages(answer.value);
    if (!stages.observed.length && !stages.forecast.length) {
      card.message('The National Weather Service has no recent stages for this gage.');
      return;
    }
    const nws = record.status === 'fulfilled' && record.value.nws ? record.value.nws : null;
    const flood = nws && nws.flood ? nws.flood : {};
    card.setSub(stages.current && answer.value.issued
      ? `Feet. Forecast issued ${momentText(answer.value.issued)}`
      : 'Feet. Observed stages only');
    const floodKey = Object.keys(FLOOD_NAMES).filter((k) => Number.isFinite(flood[k]))
      .map((k) => ({ mark: 'line', color: COLORS.flood[k], text: `${FLOOD_NAMES[k]} ${valueText(flood[k])} ft` }));
    card.setKey([
      { mark: 'line', color: COLORS.line, text: 'Observed' },
      ...(stages.forecast.length ? [{ mark: 'dash', color: COLORS.forecast, text: 'Forecast' }] : []),
      ...floodKey,
    ]);
    const made = forecastChart(stages, flood);
    card.chart(made.config, 'National Weather Service observed and forecast river stage, with flood stages.');
    if (made.offChart.length) {
      card.note(`Above the top of the chart: ${made.offChart.join(', ')}.`);
    }
    if (!stages.current) {
      card.note('No current forecast from the National Weather Service; observed stages only.');
    }
  });
}

// ------------------------------------------------------------------ well
function wellCharts(box, props, charts, alive) {
  const dailyCard = new Card(box, 'Water level, last 12 months, compared with normal for each date', charts);
  // Titled from the record once it arrives ("Water level since Nov 2015, weekly").
  const longCard = new Card(box, 'Water level, weekly', charts);
  loadDaily(props.site_no).then((record) => {
    if (!alive()) return;
    const daily = record.daily ? wellDailyChart(record.daily) : null;
    if (daily) {
      dailyCard.setSub(`Feet below land surface (up = more water), ${recordDates(record.daily)}`);
      dailyCard.setKey([{ mark: 'line', color: COLORS.line, text: 'Daily level' }, ...(daily.hasBands ? NORMAL_KEY : [])]);
      dailyCard.chart(daily.config, 'Daily water level, last 12 months, with the normal range for each date.');
      if (!daily.hasBands) {
        dailyCard.note('Too little record to show a normal range.');
      }
    } else {
      dailyCard.message('No daily record is available for this site yet.');
    }
    const longterm = record.longterm ? wellLongtermChart(record.longterm) : null;
    if (longterm) {
      const since = monthYearText(dayOf(record.longterm.start, 0));
      longCard.setTitle(`Water level since ${since}, weekly`);
      longCard.setSub(`Feet below land surface (up = more water), ${recordDates(record.longterm, record.longterm.step_days || 7)}`);
      longCard.chart(longterm, `Weekly water level since ${since}.`);
    } else {
      longCard.message('No long-term record is available for this site yet.');
    }
  }).catch((error) => {
    if (!alive()) return;
    dailyCard.message(failText(error));
    longCard.message(failText(error));
  });
}

// ------------------------------------------------------------------ putting it together
// Adds the hydrographs of a site to `parent` and returns a function that removes their charts again.
// kind: 'gage' or 'well'. options.large: the bigger charts of the Expand window (no Expand button there).
export function mountHydrographs(parent, props, kind, options = {}) {
  const box = element('div', options.large ? 'hydro hydro-large' : 'hydro');
  const charts = [];
  let mounted = true;
  const alive = () => mounted;
  if (!options.large) {
    const expand = iconButton('expand', 'Expand the charts', 'hydro-expand');
    expand.append('Expand');
    expand.addEventListener('click', () => openHydroWindow(props, kind, expand));
    box.append(expand);
  }
  parent.append(box);
  if (kind === 'gage') {
    gageLive(box, props, charts, alive);
    gageDaily(box, props, charts, alive);
    if (props.nws_lid) {
      gageForecast(box, props, charts, alive);
    }
  } else {
    wellCharts(box, props, charts, alive);
  }
  return () => {
    mounted = false;
    charts.forEach((chart) => chart.destroy());
  };
}

// ------------------------------------------------------------------ the Expand window
let windowUnmount = null;

function openHydroWindow(props, kind, opener) {
  const dialog = document.getElementById('hydro-window');
  document.getElementById('hydro-window-title').textContent = props.site_name || '';
  const body = document.getElementById('hydro-window-body');
  body.replaceChildren();
  windowUnmount = mountHydrographs(body, props, kind, { large: true });
  dialog.addEventListener('close', () => {
    if (windowUnmount) {
      windowUnmount();
      windowUnmount = null;
    }
    body.replaceChildren();
    if (opener.isConnected) opener.focus();
  }, { once: true });
  dialog.showModal();
  body.scrollTop = 0;
}

export function setupHydroWindow() {
  const dialog = document.getElementById('hydro-window');
  document.getElementById('hydro-window-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog) dialog.close();
  });
  trapTab(dialog);
}
