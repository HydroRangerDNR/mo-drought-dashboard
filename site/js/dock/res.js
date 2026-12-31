// Reservoirs. Statewide: how full is each lake? One tank per lake, the lowest first. A tank is the storage between the
// lake's lowest working level and its normal pool; the water stands at the percent that is full, the empty part has the
// lake's color on the map (how far it is below normal pool), and water over the normal line is flood storage in use. A
// last tank, set apart, is the six Missouri River dams upstream.
// A county with a lake: the last 13 months of the lake's level against its normal pool, with the gap filled; two lakes
// side by side. A county without one: the tanks, with the nearest lake marked.
// Percent full is storage and feet are level. Both are the numbers of the card, the map and the pop-up
// (data/dock/res.json, pipeline/features/g_res.py).
import {
  chartConfig, dayNumber, isoOf, shortDay, pins, textOn, INK, INK2, NAVY, GRID, AXIS, FONT_FAMILY,
} from './tools.js';
import { monthTicks, dateLabel } from '../chart-time.js';

export const files = ['dock/res.json'];

export function build(place, [file]) {
  if (!file) {
    return { title: `${place.name}: lake levels`, empty: 'Lake levels are not available today.' };
  }
  const county = place.statewide ? {} : file.counties[place.fips] || {};
  const own = (county.lakes || []).filter((id) => file.days[id]).map((id) => file.lakes.find((lake) => lake.id === id));
  return own.length ? levels(place, file, own) : tanks(place, file, county);
}

// ------------------------------------------------------------------ words
const feetText = (feet) => (feet === 0 ? 'at normal' : `${Math.abs(feet).toFixed(1)} ft ${feet < 0 ? 'below' : 'above'}`);
const poolText = (feet) => (feet === 0 ? 'at normal pool' : `${feetText(feet)} normal pool`);
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

function changeText(change) {
  return change === 0 ? 'No change in 7 days' : `${change < 0 ? 'Down' : 'Up'} ${Math.abs(change).toFixed(1)} ft in 7 days`;
}

function fullText({ full, flood }) {
  if (full === null) {
    return 'storage not reported';
  }
  if (full < 100) {
    return `${Math.round(full)}% full`;
  }
  return Math.round(flood) > 0 ? `full, with ${Math.round(flood)}% of its flood storage in use` : 'full';
}

// ------------------------------------------------------------------ the tanks
const WATER = '#A8CDE9';       // water up to normal pool: a light blue, so that the dark percent on it is easy to read
const DAMS_EMPTY = '#C9C2B6';  // the dams have no color on the map
const FULL = 100;              // y of the normal pool line: percent of the storage up to normal pool
const FLOOD_ROOM = 26;         // height over the line for the flood storage, 0 to 100% of it in use
const FLOOD_MIN = 5;           // flood storage in use is drawn at least this high: 1% of it could not be seen
const ROOMY = 110;             // px: a lower chart has no room for the third line under the tanks
const AXIS_PX = 40;
const DAMS_APART = 28;         // px between the lakes and the dams' tank

const FONT = (size, weight = 400) => `${weight} ${size}px ${FONT_FAMILY}`;
const pen = document.createElement('canvas').getContext('2d');

function textWidth(text, font) {
  pen.font = font;
  return pen.measureText(text).width;
}

// The dams as one more tank: the storage they keep for dry years.
const damsTank = (system) => ({ id: null, name: 'Six Missouri River dams upstream', short: 'Missouri River', ...system, dams: true });

// The words under a tank: the name, the level, and on a chart with room the change in 7 days.
function wordsUnder(lake, phone, roomy) {
  if (lake.dams) {
    return [lake.short, '6 dams upstream'];
  }
  if (lake.pool === null) {
    return [lake.short, 'no reading'];
  }
  const sign = lake.feet > 0 ? '+' : '';
  const level = lake.feet === null ? 'not compared' : phone ? `${sign}${lake.feet.toFixed(1)} ft` : feetText(lake.feet);
  const change = lake.change_7_days;
  const arrow = change === 0 ? 'no change' : `${change < 0 ? '▼' : '▲'} ${Math.abs(change || 0).toFixed(1)}`;
  return [lake.short, level, ...(roomy && change !== null ? [`${arrow} in 7 days`] : [])];
}

// shown: how many lakes there is room for.
function tanksTitle(place, file, nearest, shown) {
  const lake = nearest || file.lakes[0];
  if (nearest) {
    return `Nearest to ${place.name}: ${lake.name}, ${lake.feet === null ? 'not compared with normal' : poolText(lake.feet)}`;
  }
  if (lake.feet === null) {
    return 'No lake level to compare with normal pool today';
  }
  const how = `${lake.full === null ? '' : `${fullText(lake)} and `}${poolText(lake.feet)}`;
  const compared = file.lakes.filter(({ feet }) => feet !== null).length;   // the headline's count
  return shown < compared ? `The ${shown} lowest of ${compared} lakes. ${lake.name}: ${how}`
    : `${lake.name} is the lowest: ${how}`;
}

function tankTip(lake) {
  if (lake.dams) {
    return [`Storage for dry years: ${fullText(lake)}`,
      `${lake.storage.toFixed(1)} million acre-feet on ${shortDay(lake.date)}, full at ${lake.full_storage.toFixed(1)}`];
  }
  if (lake.pool === null) {
    return ['No recent reading'];
  }
  return [
    lake.feet === null ? `Level ${lake.pool.toFixed(1)} ft. Lowered each winter on a schedule`
      : `${capital(poolText(lake.feet))} (${lake.normal.toFixed(1)} ft)`,
    capital(fullText(lake)),
    lake.summer_pool ? 'Its higher summer level is kept in the flood storage' : '',
    lake.change_7_days === null ? '' : changeText(lake.change_7_days),
    lake.since ? `Below normal pool since ${lake.since_text}` : '',
  ].filter(Boolean);
}

function tanks(place, file, county) {
  const byId = new Map(file.lakes.map((lake) => [lake.id, lake]));
  const nearest = county.near ? byId.get(county.near[0]) : null;
  const classes = place.meta.view_classes.res;   // the map's own [[color, label], ...]
  const roomy = !place.phone && place.height >= ROOMY;
  const small = place.phone ? 10.5 : 11;
  const plot = place.width - (place.phone ? 0 : AXIS_PX) - 4;
  // Each tank gets the width its words need, so the tanks' places are in px of the plot. Where 13 lakes and the dams do
  // not fit (a phone), the chart shows as many lakes as do: the nearest ones of a county, else the lowest.
  const measured = (list) => list.map((lake) => {
    const words = wordsUnder(lake, place.phone, roomy);
    return { lake, words, need: Math.max(...words.map((text, line) => textWidth(text, FONT(small, line ? 400 : 600)))) + 6 };
  });
  const sum = (list) => list.reduce((total, { need }) => total + need, 0);
  let apart = file.system ? DAMS_APART : 0;
  let shown = measured([...file.lakes, ...(file.system ? [damsTank(file.system)] : [])]);
  if (sum(shown) + apart > plot) {
    apart = 0;
    shown = measured(nearest ? county.near.map((id) => byId.get(id)) : file.lakes);
    while (sum(shown) > plot) {
      shown.pop();
    }
  }
  const lakes = shown.map(({ lake }) => lake);
  const spare = (plot - apart - sum(shown)) / shown.length;
  let edge = 0;
  const at = shown.map(({ lake, need }) => {
    edge += need + spare + (lake.dams ? apart : 0);
    return edge - (need + spare) / 2;
  });
  const thick = Math.min(84, ((plot - apart) / lakes.length) * 0.6);

  const bar = (from, to, colors) => ({
    data: lakes.map((lake, i) => ({ x: at[i], y: lake.full !== null && to(lake) > from(lake) ? [from(lake), to(lake)] : null })),
    backgroundColor: colors,
    hoverBackgroundColor: colors,
    grouped: false,
    barThickness: thick,
  });
  const floodTop = ({ flood }) => FULL + (Math.round(flood) > 0 ? Math.max(FLOOD_MIN, (flood / 100) * FLOOD_ROOM) : 0);
  const empty = lakes.map((lake) => (lake.dams ? DAMS_EMPTY : classes[lake.class][0]));
  const whole = {   // the whole tank, unseen: what the pointer finds, also at a lake without storage numbers
    ...bar(() => 0, () => 0, 'rgba(0, 0, 0, 0)'), data: at.map((x) => ({ x, y: [0, FULL + FLOOD_ROOM] })),
  };
  const compared = file.lakes.filter((lake) => lake.feet !== null);
  const below = compared.filter((lake) => lake.feet < 0).length;
  return {
    title: tanksTitle(place, file, nearest, lakes.filter((lake) => !lake.dams).length),
    note: 'Percent full: water above the lowest working level',
    key: [{ color: WATER, text: 'Water' }, { color: classes[0][0], text: place.phone ? 'Empty' : 'Empty, in the map\'s color' }, { color: INK, text: 'Normal pool', mark: 'line' },
      { color: classes[3][0], text: 'Flood storage in use' }],
    summary: `A tank for each of ${lakes.length} reservoirs, filled to the share of its normal storage that is full. ${below} of `
      + `${compared.length} lakes are below normal pool. ${lakes.map((lake) => `${lake.short} ${fullText(lake)}`).join(', ')}.`,
    table: {
      columns: ['lake', 'level, ft above sea level', 'normal pool, ft', 'ft above normal pool', 'change in 7 days, ft', 'percent full',
        'percent of flood storage in use', 'storage, acre-feet', 'storage at normal pool', 'storage at lowest working level'],
      rows: [...file.lakes.map((lake) => [lake.name, lake.pool, lake.normal, lake.feet, lake.change_7_days, lake.full, lake.flood,
        lake.storage, lake.full_storage, lake.lowest_storage]),
      ...(file.system ? [['Six Missouri River dams upstream (million acre-feet)', null, null, null, null, file.system.full,
        file.system.flood, file.system.storage, file.system.full_storage, file.system.lowest_storage]] : [])],
    },
    config: chartConfig({
      datasets: [
        whole,
        bar(() => 0, (lake) => lake.full, WATER),
        bar((lake) => lake.full, () => FULL, empty),
        bar(() => FULL, floodTop, classes[3][0]),
      ],
      x: { type: 'linear', min: 0, max: plot, display: false, offset: false },
      y: {
        min: 0,
        max: FULL + FLOOD_ROOM,
        display: !place.phone,
        grid: { display: false },
        border: { display: false },
        afterBuildTicks: (scale) => { scale.ticks = [0, 50, FULL].map((value) => ({ value })); },
        afterFit: (scale) => { scale.width = place.phone ? 0 : AXIS_PX; },
        ticks: { callback: (value) => `${value}%` },
      },
      padding: { top: nearest ? 19 : 4, right: 4, bottom: roomy ? 48 : 34, left: 0 },
      tooltip: {
        filter: (item) => item.datasetIndex === 0,
        callbacks: {
          title: (items) => (items.length ? lakes[items[0].dataIndex].name : ''),
          label: (item) => tankTip(lakes[item.dataIndex]),
        },
      },
      plugins: [
        tankDrawing({ shown, thick, small, empty }),
        ...(nearest ? [pins([{ value: at[lakes.indexOf(nearest)], label: place.phone ? 'Nearest' : `Nearest, ${county.miles} miles` }])] : []),
      ],
    }),
    placeOf: ({ index }) => (lakes[index].id ? { point: lakes[index].id } : null),
    elementsOf: ({ point, fips }) => {
      const lit = point ? [point] : (file.counties[fips] || {}).lakes || [];
      return lakes.flatMap((lake, index) => (lit.includes(lake.id) ? [{ datasetIndex: 0, index }] : []));
    },
  };
}

// The tank around the water, open at the top; the normal pool line across it; the percent inside; the words under it.
function tankDrawing({ shown, thick, small, empty }) {
  return {
    id: 'tanks',
    afterDatasetsDraw(chart) {
      const { ctx, chartArea: { top, bottom } } = chart;
      const y = (value) => chart.scales.y.getPixelForValue(value);
      ctx.save();
      ctx.textAlign = 'center';
      chart.getDatasetMeta(0).data.forEach(({ x }, i) => {
        const { lake, words } = shown[i];
        const known = lake.full !== null;
        const left = Math.round(x - thick / 2);
        const right = Math.round(x + thick / 2);
        ctx.strokeStyle = NAVY;
        ctx.lineWidth = 1.5;
        ctx.setLineDash(known ? [] : [3, 3]);
        ctx.beginPath();
        ctx.moveTo(left, top);
        ctx.lineTo(left, bottom);
        ctx.lineTo(right, bottom);
        ctx.lineTo(right, top);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.textBaseline = 'middle';
        if (known) {
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(left - 5, y(FULL));
          ctx.lineTo(right + 5, y(FULL));
          ctx.stroke();
          const inWater = lake.full >= 40;   // else there is more room over the water
          ctx.fillStyle = textOn(inWater ? WATER : empty[i]);
          ctx.font = FONT(14, 700);
          ctx.fillText(lake.full < FULL ? `${Math.round(lake.full)}%` : 'Full', x, y(inWater ? lake.full / 2 : (lake.full + FULL) / 2));
        } else {
          ctx.fillStyle = INK2;
          ctx.font = FONT(small);
          const lines = lake.pool === null ? ['no', 'reading'] : ['storage', 'not', 'reported'];
          lines.forEach((text, k) => ctx.fillText(text, x, (top + bottom) / 2 + 12 * (k - (lines.length - 1) / 2), thick - 4));
        }
        ctx.textBaseline = 'top';
        words.forEach((text, line) => {
          ctx.fillStyle = line === 2 ? INK2 : INK;
          ctx.font = FONT(small, line ? 400 : 600);
          ctx.fillText(text, x, bottom + 5 + 14 * line);
        });
      });
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ 13 months of a county's lakes
const BELOW = '#D9B27C';       // the space down to the water, a tint of the map's brown
const ABOVE = '#8FB8DC';       // water over normal pool, a tint of the map's blue
const LINE = '#1F5C94';
const NORMAL_LINE = '#5B6B7C';
const TODAY_PX = 86;           // room right of a lake's line for the words about today
const TODAY_PHONE_PX = 44;
const MONTH_LABEL_PX = 46;

// Feet above normal pool in hundredths, so that no rounding error counts; a day is below normal when the card would say
// "0.1 ft below" or more.
const hundredths = (d) => Math.round(d.pool * 100) - Math.round(d.normal * 100);
const isBelow = (d) => d.normal !== null && hundredths(d) < -5;

function lakeDays(file, id) {
  const first = dayNumber(file.start);
  const { pool, normal } = file.days[id];
  return pool.map((value, i) => ({ day: first + i, pool: value, normal: normal ? normal[i] : null })).filter((d) => d.pool !== null);
}

function levelsTitle(panels) {
  const compared = panels.filter(({ lake }) => lake.compared);
  if (!compared.length) {
    const pools = panels[0].days.map((d) => d.pool);
    return `${panels[0].lake.name} ranged from ${Math.min(...pools).toFixed(1)} to ${Math.max(...pools).toFixed(1)} ft in the last 13 months`;
  }
  const count = ({ days }) => days.filter(isBelow).length;
  const [one, two] = compared;
  const total = one.days.length;
  if (!two && count(one) === 0) {
    return `${one.lake.name} was at or above normal pool on all of the last ${total} days`;
  }
  const words = (panel) => ({ 0: 'none', [panel.days.length]: 'all' }[count(panel)] || String(count(panel)));
  const start = `${two ? one.lake.short : one.lake.name} was below normal pool on ${words(one)} of the last ${total} days`;
  return two ? `${start}, ${two.lake.short} on ${words(two)}` : start;
}

// The scale of feet of one lake: its range, and round values about 25 px apart or more.
function feetScale(days) {
  const values = days.flatMap((d) => [d.pool, d.normal]).filter((v) => v !== null);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const step = [1, 2, 5, 10, 20].find((s) => (high - low) / s <= 4) || 50;
  const ticks = [];
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) {
    ticks.push(v);
  }
  const pad = Math.max(0.2, (high - low) * 0.08);
  return { min: low - pad, max: high + pad, ticks };
}

function levels(place, file, lakes) {
  const first = dayNumber(file.start);
  const span = dayNumber(file.date) - first;
  // The lakes stand side by side on one x axis in px. Each has its own scale of feet, its days, and then room for the
  // words about today.
  const plot = place.width - 8;
  const today = place.phone ? TODAY_PHONE_PX : TODAY_PX;
  const wide = plot / lakes.length - AXIS_PX - today;
  const panels = lakes.map((lake, k) => {
    const from = k * (plot / lakes.length) + AXIS_PX;
    const days = lakeDays(file, lake.id);
    return { lake, days, from, to: from + wide, axis: k ? 'y2' : 'y', scale: feetScale(days), x: (day) => from + ((day - first) / span) * wide };
  });
  const step = [1, 2, 3, 6].find((months) => (months * wide) / 13 >= MONTH_LABEL_PX) || 6;
  const months = panels.flatMap((panel) => monthTicks(first, first + span, step).map(({ value }, i) => {
    const text = dateLabel(value, false, i === 0);
    return { value: panel.x(value), text: step === 6 ? text.split(' ')[0] : text };   // no room for the year
  }));
  const line = (panel, field, look) => ({
    data: panel.days.filter((d) => d[field] !== null).map((d) => ({ x: panel.x(d.day), y: d[field], d, panel })),
    yAxisID: panel.axis,
    pointRadius: 0,
    ...look,
  });
  const compared = panels.some(({ lake }) => lake.compared);
  const latest = ({ lake, days }) => `${lake.name} is at ${days[days.length - 1].pool.toFixed(1)} ft${lake.feet === null ? '' : `, ${poolText(lake.feet)}`}.`;
  const config = chartConfig({
    type: 'line',
    datasets: panels.flatMap((panel) => [
      line(panel, 'pool', {
        borderColor: LINE,
        borderWidth: 2,
        pointHoverRadius: 4,
        pointHoverBackgroundColor: LINE,
        fill: panel.lake.compared ? { target: '+1', above: ABOVE, below: BELOW } : false,
      }),
      line(panel, 'normal', { borderColor: NORMAL_LINE, borderWidth: 1.5, borderDash: [5, 3], pointHoverRadius: 0 }),
    ]),
    x: {
      type: 'linear',
      min: 0,
      max: plot,
      border: { display: false },
      afterBuildTicks: (scale) => { scale.ticks = months.map(({ value }) => ({ value })); },
      ticks: { callback: (value, i) => months[i].text },
    },
    y: { display: false, min: panels[0].scale.min, max: panels[0].scale.max },
    padding: { top: panels.length > 1 ? 17 : 4, right: 8, left: 0 },
    interaction: { mode: 'nearest', axis: 'x', intersect: false },
    tooltip: {
      filter: ({ datasetIndex }) => datasetIndex % 2 === 0,
      callbacks: {
        title: (items) => (items.length ? `${items[0].raw.panel.lake.name}, ${shortDay(isoOf(items[0].raw.d.day))}` : ''),
        label: ({ raw: { d, panel: { lake, days } } }) => {
          const feet = d === days[days.length - 1] ? lake.feet : hundredths(d) / 100;   // today: the number on the card
          return [`${d.pool.toFixed(2)} ft`, ...(d.normal === null ? [] : [capital(poolText(feet))])];
        },
      },
    },
    plugins: [lakePanels(panels, place.phone)],
  });
  config.options.scales.y2 = { display: false, ...(panels[1] ? { min: panels[1].scale.min, max: panels[1].scale.max } : {}) };
  return {
    title: levelsTitle(panels),
    note: compared ? 'Days with a reading. Level in feet above sea level' : 'Ameren Missouri lowers the lake each winter on a schedule',
    key: [{ color: LINE, text: 'Lake level', mark: 'line' }, ...(compared ? [{ color: NORMAL_LINE, text: 'Normal pool', mark: 'dash' },
      { color: BELOW, text: place.phone ? 'Below' : 'Below normal' }, { color: ABOVE, text: place.phone ? 'Above' : 'Above normal' }] : [])],
    summary: `The daily lake level since ${shortDay(file.start)}, ${file.start.slice(0, 4)}. ${panels.map(latest).join(' ')}`,
    table: {
      columns: ['lake', 'day', 'level, ft above sea level', 'normal pool, ft'],
      rows: panels.flatMap(({ lake, days }) => days.map((d) => [lake.name, isoOf(d.day), d.pool, d.normal])),
    },
    config,
    placeOf: ({ datasetIndex }) => ({ point: panels[Math.floor(datasetIndex / 2)].lake.id }),
    elementsOf: ({ point }) => panels.flatMap(({ lake, days }, k) => (lake.id === point ? [{ datasetIndex: 2 * k, index: days.length - 1 }] : [])),
  };
}

// Each lake's scale of feet behind its line, and today's distance from normal pool after it.
function lakePanels(panels, phone) {
  return {
    id: 'lakePanels',
    beforeDatasetsDraw({ ctx, scales, chartArea: { bottom } }) {
      ctx.save();
      ctx.font = FONT(11);
      ctx.fillStyle = INK2;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 1;
      const rule = (panel, y, color) => {
        ctx.strokeStyle = color;
        ctx.beginPath();
        ctx.moveTo(panel.from, Math.round(y) + 0.5);
        ctx.lineTo(panel.to, Math.round(y) + 0.5);
        ctx.stroke();
      };
      panels.forEach((panel) => {
        panel.scale.ticks.forEach((feet) => {
          const y = scales[panel.axis].getPixelForValue(feet);
          rule(panel, y, GRID);
          ctx.fillText(String(feet), panel.from - 7, y);
        });
        rule(panel, bottom, AXIS);
      });
      ctx.restore();
    },
    afterDatasetsDraw({ ctx, scales, chartArea: { top, bottom } }) {
      ctx.save();
      ctx.fillStyle = INK;
      ctx.textAlign = 'left';
      panels.forEach(({ lake, days, from, to, axis }) => {
        const last = days[days.length - 1];
        const y = scales[axis].getPixelForValue(last.pool);
        const goal = last.normal === null ? y : scales[axis].getPixelForValue(last.normal);
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(to + 4, y);
        ctx.lineTo(to + 4, goal);
        ctx.stroke();
        const lowest = days.every((d) => d.pool >= last.pool);
        const words = [
          lake.feet === null ? `${last.pool.toFixed(1)} ft` : `${Math.abs(lake.feet).toFixed(1)} ft`,
          lake.feet === null ? 'today' : `${lake.feet > 0 ? 'above' : lake.feet < 0 ? 'below' : 'from'}${phone ? '' : ' normal'}`,
          ...(lowest && !phone ? ['13-month low'] : []),
        ];
        const tall = 13 * words.length;
        const start = Math.min(Math.max((y + goal) / 2 - tall / 2, top), bottom - tall);
        ctx.textBaseline = 'top';
        words.forEach((text, k) => {
          ctx.font = FONT(k ? 11 : 12.5, k ? 400 : 700);
          ctx.fillText(text, to + 10, start + 13 * k);
        });
        if (panels.length > 1) {
          ctx.textBaseline = 'bottom';
          ctx.font = FONT(11, 600);
          ctx.fillText(lake.name, from, top - 3);
        }
      });
      ctx.restore();
    },
  };
}
