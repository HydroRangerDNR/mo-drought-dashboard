// Reservoirs: the pop-up charts of a lake on the "Reservoirs" map view (Streams tab). The view itself (diamonds
// colored by pool level compared with the normal pool, the hover line, the pop-up text and the right rail) is written
// by the data pipeline (pipeline/features/f_reservoirs.py); this module adds the charts under the pop-up text:
//   - Lake level, last 30 days, and last 13 months: the daily level (the last reading of each day), the normal pool as a
//     dashed line (it follows the season at the lakes where the Corps of Engineers sets it by season) and the top of the
//     flood storage. On the 30-day chart that top is drawn only when it lies near the level, as on the river forecast
//     chart, so a month of small changes is not flattened into a straight line; otherwise a note gives it. The newest
//     day is marked and labeled.
//   - Storage, last 13 months: the percent of the storage up to normal pool that is full (and of the flood storage in
//     use, when the lake used it in these months), when the Corps reports storage.
// The words are those of the bottom chart (js/dock/res.js); the Corps calls the same things pool elevation, conservation
// pool and flood control pool.
// Lake of the Ozarks is not compared with a normal pool (Ameren Missouri lowers it on a seasonal schedule): its
// charts have no normal pool line, and its file's note goes under the 13-month chart.
// Everything comes from data/reservoirs/<id>.json, written each morning; the page calls no outside service.

const VIEW = 'res';
const DAY = 24 * 60 * 60 * 1000;
const MONTH_DAYS = 30;

// ------------------------------------------------------------------ small helpers
// Day i of a daily record that starts on "2025-11-22", in milliseconds (00:00 UTC of that day, as the hydrographs).
function dayOf(start, i) {
  const [y, m, d] = start.split('-').map(Number);
  return Date.UTC(y, m - 1, d) + i * DAY;
}

// [[ms, value or null], ...] for a daily series; the last `days` days when days is given.
function dailyPoints(start, values, days) {
  const all = (values || []).map((v, i) => [dayOf(start, i), Number.isFinite(v) ? v : null]);
  return days ? all.slice(-days) : all;
}

function hasValue(points) {
  return points.some(([, v]) => v !== null);
}

function lastValue(points) {
  for (let i = points.length - 1; i >= 0; i -= 1) {
    if (points[i][1] !== null) return points[i];
  }
  return null;
}

function feet(v) {
  return `${v.toFixed(2)} ft`;
}

// ------------------------------------------------------------------ chart touches
// Marks the newest value of the first series with a dot and labels it ("909.00 ft"), left of the dot, above the line
// (below it when there is no room above).
function latestPointPlugin(text) {
  return {
    id: 'latestPoint',
    afterDatasetsDraw(chart) {
      const meta = chart.getDatasetMeta(0);
      const data = chart.data.datasets[0].data;
      let i = data.length - 1;
      while (i >= 0 && !Number.isFinite(data[i].y)) i -= 1;
      if (i < 0 || !meta.data[i]) return;
      const { x, y } = meta.data[i].getProps(['x', 'y'], true);
      const { ctx, chartArea } = chart;
      ctx.save();
      ctx.beginPath();
      ctx.arc(x, y, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = chart.data.datasets[0].borderColor;
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = '#FFFFFF';
      ctx.fill();
      ctx.stroke();
      const label = text(data[i].y);
      ctx.font = `600 11px ${getComputedStyle(document.body).fontFamily}`;
      ctx.textAlign = 'right';
      const above = y - 18 >= chartArea.top;
      ctx.textBaseline = above ? 'bottom' : 'top';
      const ty = above ? y - 6 : y + 6;
      ctx.lineWidth = 3;
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.92)';
      ctx.strokeText(label, x - 4, ty);
      ctx.fillStyle = '#151515';
      ctx.fillText(label, x - 4, ty);
      ctx.restore();
    },
  };
}

// The 30-day chart labels a day each week, ending on the newest day (the shared chart labels months for a month).
function weeklyDayAxis(config, points, time) {
  const last = points[points.length - 1][0];
  const ticks = [];
  for (let t = last; t >= points[0][0]; t -= 7 * DAY) ticks.unshift(t);
  const x = config.options.scales.x;
  x.afterBuildTicks = (scale) => { scale.ticks = ticks.map((value) => ({ value })); };
  x.ticks.callback = (v) => time.calendarText(v).split(',')[0];
}

// Feet on the value axis: whole feet, or tenths when a month of small changes puts ticks between whole feet (the
// shared axis rounds to about three digits, which would label 657.5 "658" twice).
function feetAxis(config) {
  config.options.scales.y.ticks.callback = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1));
}

// Tooltip values with the precision the Corps reports (pool to 0.01 ft; percents whole).
function tooltipValues(config, format) {
  config.options.plugins.tooltip.callbacks.label = (item) => `${item.dataset.label}: ${format(item.raw.y)}`;
}

// ------------------------------------------------------------------ the cards
// The top of the flood storage is drawn on the 30-day chart only when it lies within the range of the pool and
// normal pool plus 15% (the river forecast chart's rule).
function floodFits(flood, pool, normal) {
  const values = pool.concat(normal).map(([, v]) => v).filter((v) => v !== null);
  const low = Math.min(...values);
  const high = Math.max(...values);
  return flood <= high + Math.max(high - low, 1) * 0.15;
}

function poolCard(record, ctx, days) {
  const { COLORS, time } = ctx.charts;
  const title = days ? 'Lake level, last 30 days' : 'Lake level, last 13 months';
  const pool = dailyPoints(record.daily.start, record.daily.pool, days);
  const normal = record.compared ? dailyPoints(record.daily.start, record.daily.normal_pool, days) : [];
  if (!hasValue(pool)) {
    return { title, message: 'The Corps of Engineers reported no level for this lake in this period.' };
  }
  const flood = Number.isFinite(record.flood_pool) ? record.flood_pool : null;
  const drawFlood = flood !== null && (!days || floodFits(flood, pool, normal));
  const floodText = flood !== null ? `Top of flood storage ${flood.toFixed(1)} ft` : '';
  const key = [{ mark: 'line', color: COLORS.line, text: 'Lake level' }];
  const series = [{ label: 'Lake level', points: pool, color: COLORS.line }];
  if (hasValue(normal)) {
    // The hydrographs' gray for "normal" (their median line), dashed.
    key.push({ mark: 'dash', color: COLORS.median, text: 'Normal pool' });
    series.push({ label: 'Normal pool', points: normal, color: COLORS.median, dash: true });
  }
  if (drawFlood) {
    key.push({ mark: 'line', color: COLORS.flood.minor, text: floodText });
  }
  const notes = [];
  if (flood !== null && !drawFlood) notes.push(`${floodText}, above this chart.`);
  if (!days && record.note) notes.push(record.note);
  const [newestDay, newest] = lastValue(pool);
  return {
    title,
    subtitle: `Feet above sea level, ${time.calendarText(pool[0][0])} to ${time.calendarText(pool[pool.length - 1][0])}`,
    key,
    notes,
    label: `${title}. Newest: ${feet(newest)} on ${time.calendarText(newestDay)}.`,
    chart: () => {
      const config = ctx.charts.timeSeriesChart({
        series,
        lines: drawFlood ? [{ value: flood, color: COLORS.flood.minor, text: floodText }] : [],
        unit: 'ft',
      });
      if (!config) return 'The Corps of Engineers reported no level for this lake in this period.';
      if (days) weeklyDayAxis(config, pool, time);
      feetAxis(config);
      tooltipValues(config, feet);
      config.plugins.push(latestPointPlugin(feet));
      return config;
    },
  };
}

function storageCard(record, ctx) {
  const { COLORS, time } = ctx.charts;
  const full = dailyPoints(record.daily.start, record.daily.conservation_percent);
  const flood = dailyPoints(record.daily.start, record.daily.flood_percent);
  const usedFlood = flood.some(([, v]) => v !== null && v > 0);
  const percent = (v) => `${Math.round(v)}%`;
  const series = [{ label: 'Percent full', points: full, color: COLORS.line }];
  const key = [{ mark: 'line', color: COLORS.line, text: 'Storage, percent full' }];
  if (usedFlood) {
    series.push({ label: 'Flood storage in use', points: flood, color: COLORS.flood.minor });
    key.push({ mark: 'line', color: COLORS.flood.minor, text: 'Flood storage, percent in use' });
  }
  const [newestDay, newest] = lastValue(full);
  return {
    title: 'Storage, last 13 months',
    subtitle: `100% = full to normal pool, ${time.calendarText(full[0][0])} to ${time.calendarText(full[full.length - 1][0])}`,
    key,
    label: `Storage, last 13 months. Newest: ${percent(newest)} full on ${time.calendarText(newestDay)}.`,
    chart: () => {
      const config = ctx.charts.timeSeriesChart({ series, unit: 'percent' });
      if (!config) return 'The Corps of Engineers reported no storage for this lake in this period.';
      Object.assign(config.options.scales.y, { min: 0, max: 100 });
      config.options.scales.y.ticks.stepSize = 25;
      config.options.scales.y.ticks.callback = (v) => `${v}%`;
      tooltipValues(config, percent);
      config.plugins.push(latestPointPlugin(percent));
      return config;
    },
  };
}

// ------------------------------------------------------------------ the hook
export async function popupCards(feature, ctx) {
  if (feature.kind !== 'point' || feature.view !== VIEW) {
    return [];
  }
  const record = await ctx.data.optional(`reservoirs/${encodeURIComponent(feature.properties.id)}.json`);
  if (!record || !record.daily || !Array.isArray(record.daily.pool)) {
    return [{ title: 'Lake level', message: 'No daily record is available for this lake yet.' }];
  }
  const cards = [poolCard(record, ctx, MONTH_DAYS), poolCard(record, ctx, null)];
  const shares = record.daily.conservation_percent;
  if (Array.isArray(shares) && shares.some(Number.isFinite)) {
    cards.push(storageCard(record, ctx));
  }
  return cards;
}
