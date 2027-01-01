// Reservoirs. Statewide: how full is each lake? One tank per lake, the lowest first. A tank is the storage between the
// lake's lowest operating level and its normal pool; the water stands at the percent that is full, and water over the
// normal line is flood storage in use. The lake's diamond from the map stands beside its feet below or above normal, the
// number it is colored by. A last tank, set apart, is the six Missouri River dams upstream.
// A county with a lake: the last 13 months of the lake's level against its normal pool, with the gap filled; two lakes
// side by side. A county without one: the tanks, with the nearest lake marked.
// Percent full is storage and feet are level. Both are the numbers of the card, the map and the pop-up
// (data/dock/res.json, pipeline/features/g_res.py).
import {
  chartConfig, dayNumber, isoOf, shortDay, pins, INK, INK2, NAVY, GRID, AXIS, FONT_FAMILY,
} from './tools.js';
import { monthTicks, dateLabel } from '../chart-time.js';

export const files = ['dock/res.json'];

export function build(place, [file]) {
  if (!file || !file.lakes.length) {
    return { title: `${place.name}: lake levels`, empty: 'Lake levels are not available today.' };
  }
  const byId = new Map(file.lakes.map((lake) => [lake.id, lake]));
  const { lakes = [], near = [], miles } = file.counties[place.fips] || {};   // a county's lakes or the nearest ones; neither statewide
  const own = lakes.map((id) => byId.get(id));
  const withDays = own.filter(({ id }) => file.days[id]);
  return withDays.length ? levels(place, file, withDays) : tanks(place, file, { silent: own, near: near.map((id) => byId.get(id)), miles });
}

// ------------------------------------------------------------------ words
const feetText = (feet) => (feet === 0 ? 'at normal' : `${Math.abs(feet).toFixed(1)} ft ${feet < 0 ? 'below' : 'above'}`);
const poolText = (feet) => (feet === 0 ? 'at normal pool' : `${feetText(feet)} normal pool`);
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const andList = (words) => [words.slice(0, -1).join(', '), words[words.length - 1]].filter(Boolean).join(' and ');

function changeText(change) {
  return change === 0 ? 'No change in 7 days' : `${change < 0 ? 'Down' : 'Up'} ${Math.abs(change).toFixed(1)} ft in 7 days`;
}

// Why a lake has no feet below or above normal, or null when it has.
function noFeet(lake) {
  if (lake.pool === null) {
    return 'no recent reading';
  }
  return lake.feet !== null ? null : lake.compared ? 'normal pool not available' : 'not compared with normal';
}

function fullText({ full, flood, compared }) {
  if (full === null) {
    return `storage not ${compared ? 'available' : 'reported'}`;
  }
  if (full < 100) {
    return `${Math.round(full)}% full`;
  }
  return Math.round(flood) > 0 ? `full, with ${Math.round(flood)}% of its flood storage in use` : 'full';
}

// ------------------------------------------------------------------ the tanks
const WATER = '#A8CDE9';       // water up to normal pool: a light blue, so that the dark percent on it is easy to read
const EMPTY = '#F1F4F7';
const FLOOD = '#12808F';       // not the map's blue, which means more than 2 ft above normal
const OUTLINE = '#8A97A6';     // gray, so that the navy mark of the lake pointed at on the map stands out
const FULL = 100;              // y of the normal pool line: percent of the storage up to normal pool
const FLOOD_ROOM = 26;         // height over the line for the flood storage, 0 to 100% of it in use
const FLOOD_MIN_PX = 5;        // flood storage in use is drawn at least this high: 1% of it could not be seen
const ROOMY = 110;             // px: a lower chart has no room for the third line under the tanks
const AXIS_PX = 40;
const DAMS_APART = 28;         // px between the lakes and the dams' tank
const DIAMOND = 4.5;           // px from the middle to a corner of a lake's diamond
const DIAMOND_PX = 13;         // its width and the space after it

const FONT = (size, weight = 400) => `${weight} ${size}px ${FONT_FAMILY}`;
const pen = document.createElement('canvas').getContext('2d');

function textWidth(text, font) {
  pen.font = font;
  return pen.measureText(text).width;
}

// The dams as one more tank: the storage they keep for dry years.
const damsTank = (system) => ({ id: null, name: 'Six Missouri River dams upstream', short: 'Missouri River', ...system, dams: true });

// The words under a tank: the name, the level ("8.1 ft below", or "-8.1 ft" where that does not fit), and on a chart with
// room the change in 7 days. tankDrawing writes what the numbers of a line are once, at its start.
function wordsUnder(lake, brief, roomy) {
  if (lake.dams) {
    return [lake.short, '6 dams upstream'];
  }
  if (lake.pool === null) {
    return [lake.short, 'no reading'];
  }
  const sign = lake.feet > 0 ? '+' : '';
  const level = lake.feet === null ? (lake.compared ? 'not available' : 'not compared')
    : brief ? `${sign}${lake.feet.toFixed(1)} ft` : feetText(lake.feet);
  const change = lake.change_7_days;
  const arrow = change === 0 ? 'no change' : `${change < 0 ? '▼' : '▲'} ${Math.abs(change || 0).toFixed(1)} ft`;
  return [lake.short, level, ...(roomy && change !== null ? [arrow] : [])];
}

const TIED_NAMED = 3;   // lakes equally low that the title names; more are counted

// silent: the county's own lakes, when none has a recent reading. shown: how many lakes there is room for.
function tanksTitle(place, file, { nearest, silent, shown }) {
  const lake = file.lakes[0];
  if (nearest) {
    return `Nearest to ${place.name}: ${nearest.name}, ${noFeet(nearest) || poolText(nearest.feet)}`;
  }
  if (silent.length) {
    const who = silent.length > 1 ? `${andList(silent.map(({ short }) => short))} have` : `${silent[0].name} has`;
    return `${who} no recent reading${lake.feet === null ? '' : `. Lowest in the state: ${lake.short}, ${feetText(lake.feet)}`}`;
  }
  if (lake.feet === null) {
    return 'No lake level to compare with normal pool today';
  }
  if (lake.feet >= 0) {
    return `No lake is below normal pool. ${lake.name} is the closest, ${poolText(lake.feet)}`;
  }
  const compared = file.lakes.filter(({ feet }) => feet !== null);   // as many as the headline counts
  const tied = compared.filter(({ feet }) => feet === lake.feet);
  if (tied.length > 1) {
    return `${tied.length > TIED_NAMED ? `${tied.length} lakes` : andList(tied.map(({ short }) => short))} are the lowest: ${poolText(lake.feet)}`;
  }
  const how = `${lake.full === null ? '' : `${fullText(lake)} and `}${poolText(lake.feet)}`;
  return shown < compared.length ? `The ${shown} lowest of ${compared.length} lakes. ${lake.name}: ${how}`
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
    ...(lake.feet === null ? [`Lake level ${lake.pool.toFixed(1)} ft above sea level`,
      lake.compared ? 'Normal pool not available' : 'Not compared: lowered each winter on a schedule']
      : [`${capital(poolText(lake.feet))} (${lake.normal.toFixed(1)} ft)`]),
    capital(fullText(lake)),
    lake.change_7_days === null ? '' : changeText(lake.change_7_days),
    lake.since ? `Below normal pool since ${lake.since_text}` : '',
  ].filter(Boolean);
}

const floodInUse = ({ flood }) => Math.round(flood) > 0;

function tanks(place, file, { silent, near, miles }) {
  const nearest = near[0];
  const classes = place.meta.view_classes.res;   // the map's own [[color, label], ...]
  const roomy = !place.phone && place.height >= ROOMY;
  const small = place.phone ? 10.5 : 11;
  const plot = place.width - (place.phone ? 0 : AXIS_PX) - 4;
  // Each tank gets the width its words need, so the tanks' places are in px of the plot. Where 13 lakes and the dams do
  // not fit even with brief words (a phone), the chart shows as many lakes as do: the nearest ones of a county, else the
  // lowest.
  let brief = place.phone;
  const measured = (list) => list.map((lake) => {
    const words = wordsUnder(lake, brief, roomy);
    const widths = words.map((text, line) => textWidth(text, FONT(small, line ? 400 : 600)) + (line === 1 && !lake.dams ? DIAMOND_PX : 0));
    return { lake, words, need: Math.max(...widths) + 6 };
  });
  const sum = (list) => list.reduce((total, { need }) => total + need, 0);
  let apart = file.system ? DAMS_APART : 0;
  const all = [...file.lakes, ...(file.system ? [damsTank(file.system)] : [])];
  let shown = measured(all);
  if (sum(shown) + apart > plot && !brief) {
    brief = true;
    shown = measured(all);
  }
  if (sum(shown) + apart > plot) {
    apart = 0;
    shown = measured(nearest ? near : file.lakes);
    while (sum(shown) > plot) {
      shown.pop();
    }
  }
  const drawn = shown.map(({ lake }) => lake);
  const lakes = drawn.filter((lake) => !lake.dams);
  const dams = drawn.find((lake) => lake.dams);
  // The tanks stand as evenly as their words let them: those whose words need less than the rest's share all get it.
  let share = 0;
  shown.forEach(() => {
    const wider = shown.filter(({ need }) => share && need > share);
    share = (plot - apart - sum(wider)) / (shown.length - wider.length);
  });
  let edge = 0;
  const at = shown.map(({ lake, need }) => {
    const width = Math.max(need, share);
    edge += width + (lake.dams ? apart : 0);
    return edge - width / 2;
  });
  const thick = Math.min(84, ((plot - apart) / drawn.length) * 0.6);

  const compared = file.lakes.filter((lake) => lake.feet !== null);
  const below = compared.filter((lake) => lake.feet < 0).length;
  const says = (lake) => `${lake.short} ${lake.pool === null ? 'no recent reading' : fullText(lake)}`;
  return {
    title: tanksTitle(place, file, { nearest, silent, shown: lakes.length }),
    note: '100% = full to normal pool',
    key: [
      { color: WATER, text: 'Water' },
      ...(drawn.some(({ full }) => full !== null && full < FULL) ? [{ color: EMPTY, text: 'Empty' }] : []),
      { color: INK, text: 'Normal pool', mark: 'line' },
      ...(drawn.some(floodInUse) ? [{ color: FLOOD, text: 'Flood storage in use' }] : []),
    ],
    summary: `A tank for each of ${lakes.length} lakes, filled to the share of its normal storage that is full. ${below} of `
      + `${compared.length} lakes are below normal pool. ${lakes.map(says).join(', ')}.`
      + `${dams ? ` A separate tank shows the storage for dry years of the six Missouri River dams upstream: ${fullText(dams)}.` : ''}`,
    table: {
      columns: ['lake', 'level, ft above sea level', 'normal pool, ft', 'ft above normal pool', 'change in 7 days, ft', 'percent full',
        'percent of flood storage in use', 'storage, acre-feet', 'storage at normal pool', 'storage at lowest operating level'],
      rows: [...file.lakes.map((lake) => [lake.name, lake.pool, lake.normal, lake.feet, lake.change_7_days, lake.full, lake.flood,
        lake.storage, lake.full_storage, lake.lowest_storage]),
      ...(file.system ? [['Six Missouri River dams upstream (million acre-feet)', null, null, null, null, file.system.full,
        file.system.flood, file.system.storage, file.system.full_storage, file.system.lowest_storage]] : [])],
    },
    config: chartConfig({
      datasets: [{   // the whole tank, unseen: what the pointer finds. tankDrawing draws what is in it
        data: at.map((x) => ({ x, y: [0, FULL + FLOOD_ROOM] })),
        backgroundColor: 'rgba(0, 0, 0, 0)',
        hoverBackgroundColor: 'rgba(0, 0, 0, 0)',
        barThickness: thick,
      }],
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
        callbacks: {
          title: (items) => (items.length ? drawn[items[0].dataIndex].name : ''),
          label: (item) => tankTip(drawn[item.dataIndex]),
        },
      },
      plugins: [
        tankDrawing({ shown, thick, small, classes, starts: ['', brief && !place.phone ? 'Vs normal' : '', roomy ? 'In 7 days' : ''] }),
        ...(nearest ? [pins([{ value: at[drawn.indexOf(nearest)], label: place.phone ? 'Nearest' : `Nearest, ${miles} miles` }])] : []),
      ],
    }),
    placeOf: ({ index }) => (drawn[index].id ? { point: drawn[index].id } : null),
    elementsOf: ({ point, fips }) => {
      const lit = point ? [point] : (file.counties[fips] || {}).lakes || [];
      return drawn.flatMap((lake, index) => (lit.includes(lake.id) ? [{ datasetIndex: 0, index }] : []));
    },
  };
}

// The water and the empty part; the tank around them, open at the top; the normal pool line across it; the percent
// inside; the words under it, with the lake's diamond from the map (map-symbols.js). starts: the words before each line.
function tankDrawing({ shown, thick, small, classes, starts }) {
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
        if (known) {
          const fill = (from, height, color) => {
            ctx.fillStyle = color;
            ctx.fillRect(left, from - height, right - left, height);
          };
          fill(bottom, bottom - y(lake.full), WATER);
          fill(y(lake.full), y(lake.full) - y(FULL), EMPTY);
          if (floodInUse(lake)) {
            fill(y(FULL), Math.max(FLOOD_MIN_PX, y(FULL) - y(FULL + (lake.flood / 100) * FLOOD_ROOM)), FLOOD);
          }
        }
        ctx.strokeStyle = OUTLINE;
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
          ctx.fillStyle = INK;
          ctx.font = FONT(14, 700);
          ctx.fillText(lake.full < FULL ? `${Math.round(lake.full)}%` : 'Full', x, y(inWater ? lake.full / 2 : (lake.full + FULL) / 2));
        } else {
          ctx.fillStyle = INK2;
          ctx.font = FONT(small);
          const lines = lake.pool === null ? ['no', 'reading'] : ['storage', 'not', lake.compared ? 'available' : 'reported'];
          lines.forEach((text, k) => ctx.fillText(text, x, (top + bottom) / 2 + 12 * (k - (lines.length - 1) / 2), thick - 4));
        }
        ctx.textBaseline = 'top';
        words.forEach((text, line) => {
          const symbol = line === 1 && !lake.dams;
          ctx.font = FONT(small, line ? 400 : 600);
          if (symbol) {
            drawDiamond(ctx, x - (ctx.measureText(text).width + DIAMOND_PX) / 2 + DIAMOND, bottom + 24.5, classes[lake.class][0]);
          }
          ctx.fillStyle = line === 2 ? INK2 : INK;
          ctx.fillText(text, x + (symbol ? DIAMOND_PX / 2 : 0), bottom + 5 + 14 * line);
        });
      });
      ctx.textAlign = 'left';
      ctx.fillStyle = INK2;
      ctx.font = FONT(small);
      starts.forEach((text, line) => ctx.fillText(text, 0, bottom + 5 + 14 * line));
      ctx.restore();
    },
  };
}

function drawDiamond(ctx, x, y, color) {
  ctx.beginPath();
  ctx.moveTo(x, y - DIAMOND);
  ctx.lineTo(x + DIAMOND, y);
  ctx.lineTo(x, y + DIAMOND);
  ctx.lineTo(x - DIAMOND, y);
  ctx.closePath();
  ctx.fillStyle = color;
  ctx.fill();
  ctx.strokeStyle = NAVY;
  ctx.lineWidth = 1;
  ctx.stroke();
}

// ------------------------------------------------------------------ 13 months of a county's lakes
const BELOW = '#D9B27C';       // the space down to the water, a tint of the map's brown
const ABOVE = '#8FB8DC';       // water over normal pool, a tint of the map's blue
const LINE = '#1F5C94';
const NORMAL_LINE = '#5B6B7C';
const TODAY_GAP = 10;          // px between a lake's line and the words about today
const MONTH_LABEL_PX = 46;
const NEAR = 2;                // feet: the map's class "within 2 ft of normal"

// The days with a reading: { day, pool, normal, feet }, feet above normal pool as the card rounds them.
function lakeDays(file, id) {
  const first = dayNumber(file.start);
  const { pool, normal, feet } = file.days[id];
  return pool.map((value, i) => ({ day: first + i, pool: value, normal: normal ? normal[i] : null, feet: feet ? feet[i] : null }))
    .filter((d) => d.pool !== null);
}

// Today, and the most the lake was below normal pool in the 13 months. A lake that stayed near normal is told so: a count
// of its days below normal would sound like a drought.
function levelsTitle(panels, today) {
  const known = panels.map(({ lake, days }) => {
    const compared = days.filter(({ feet }) => feet !== null);
    return { lake, worst: compared.reduce((a, b) => (b.feet < a.feet ? b : a), compared[0]) };
  }).filter(({ worst }) => worst);
  if (!known.length) {
    const pools = panels[0].days.map((d) => d.pool);
    return `${panels[0].lake.name} ranged from ${Math.min(...pools).toFixed(1)} to ${Math.max(...pools).toFixed(1)} ft in the last 13 months`;
  }
  const [{ lake, worst }, two] = known;
  if (two) {
    const names = known.map((one) => one.lake.short);
    const most = known.map((one, i) => `${names[i]} ${one.worst.feet < 0 ? `${Math.abs(one.worst.feet).toFixed(1)} ft` : 'never below'}`);
    return known.every((one) => one.worst.feet >= 0) ? `${andList(names)} were never below normal pool in the last 13 months`
      : `Furthest below normal pool in 13 months: ${most.join(', ')}`;
  }
  if (worst.feet >= 0) {
    return `${lake.name} was never below normal pool in the last 13 months`;
  }
  if (worst.feet >= -NEAR) {
    return `${lake.name} was never more than ${Math.abs(worst.feet).toFixed(1)} ft below normal pool in 13 months`;
  }
  const day = isoOf(worst.day);
  const when = day.slice(0, 4) === today.slice(0, 4) ? shortDay(day) : fullDay(worst.day);
  if (lake.feet === null) {
    return `${lake.name} was as much as ${poolText(worst.feet)} on ${when}`;
  }
  return lake.feet <= worst.feet ? `${lake.name} is ${poolText(lake.feet)}, the most in 13 months`
    : `${lake.name} is ${poolText(lake.feet)}, after as much as ${feetText(worst.feet)} on ${when}`;
}

// "Dec 1, 2026": the 13 months hold two Decembers.
const fullDay = (day) => `${shortDay(isoOf(day))}, ${isoOf(day).slice(0, 4)}`;

// The words after a lake's line: today's distance from normal pool.
function todayWords({ lake, days }, phone) {
  const { pool } = days[days.length - 1];
  const lowest = days.every((d) => d.pool >= pool);
  return [
    `${(lake.feet === null ? pool : Math.abs(lake.feet)).toFixed(1)} ft`,
    lake.feet === null ? 'today' : `${lake.feet > 0 ? 'above' : lake.feet < 0 ? 'below' : 'from'}${phone ? '' : ' normal'}`,
    ...(lowest && !phone ? ['13-month low'] : []),
  ];
}
const TODAY_FONTS = [FONT(12.5, 700), FONT(11), FONT(11)];

// The scale of feet of one lake: its range, and round values about 25 px apart or more. At least LEAST_FEET tall, so that a
// lake that stayed within 2 ft of normal does not look like one in a deep drought.
const LEAST_FEET = 8;
function feetScale(days) {
  const values = days.flatMap((d) => [d.pool, d.normal]).filter((v) => v !== null);
  const spare = Math.max(0, LEAST_FEET - (Math.max(...values) - Math.min(...values))) / 2;
  const low = Math.min(...values) - spare;
  const high = Math.max(...values) + spare;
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
  const measured = lakes.map((lake) => {
    const days = lakeDays(file, lake.id);
    return { lake, days, words: todayWords({ lake, days }, place.phone) };
  });
  const today = TODAY_GAP + Math.ceil(Math.max(...measured.flatMap(({ words }) => words.map((text, k) => textWidth(text, TODAY_FONTS[k])))));
  const wide = plot / lakes.length - AXIS_PX - today;
  const panels = measured.map((one, k) => {
    const from = k * (plot / lakes.length) + AXIS_PX;
    const x = (day) => from + ((day - first) / span) * wide;
    return { ...one, from, to: from + wide, axis: k ? 'y2' : 'y', scale: feetScale(one.days), x };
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
  const some = (test) => panels.some(({ days }) => days.some(test));
  const latest = ({ lake, days }) => `${lake.name} is at ${days[days.length - 1].pool.toFixed(1)} ft${lake.feet === null ? '' : `, ${poolText(lake.feet)}`}.`;
  const config = chartConfig({
    type: 'line',
    datasets: panels.flatMap((panel) => [
      line(panel, 'pool', {
        borderColor: LINE,
        borderWidth: 2,
        pointHoverRadius: 4,
        pointHoverBackgroundColor: LINE,
        fill: panel.days.some((d) => d.normal !== null) ? { target: '+1', above: ABOVE, below: BELOW } : false,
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
        title: (items) => (items.length ? `${items[0].raw.panel.lake.name}, ${fullDay(items[0].raw.d.day)}` : ''),
        label: ({ raw: { d } }) => [`${d.pool.toFixed(2)} ft above sea level`, ...(d.feet === null ? [] : [capital(poolText(d.feet))])],
      },
    },
    plugins: [lakePanels(panels)],
  });
  config.options.scales.y2 = { display: false, ...(panels[1] ? { min: panels[1].scale.min, max: panels[1].scale.max } : {}) };
  return {
    title: levelsTitle(panels, file.date),
    note: 'Feet above sea level',
    key: [
      { color: LINE, text: 'Lake level', mark: 'line' },
      ...(some((d) => d.normal !== null) ? [{ color: NORMAL_LINE, text: 'Normal pool', mark: 'dash' }] : []),
      ...(some((d) => d.feet < 0) ? [{ color: BELOW, text: place.phone ? 'Below' : 'Below normal' }] : []),
      ...(some((d) => d.feet > 0) ? [{ color: ABOVE, text: place.phone ? 'Above' : 'Above normal' }] : []),
    ],
    summary: `The daily lake level since ${shortDay(file.start)}, ${file.start.slice(0, 4)}. ${panels.map(latest).join(' ')}`,
    table: {
      columns: ['lake', 'day', 'level, ft above sea level', 'normal pool, ft', 'ft above normal pool'],
      rows: panels.flatMap(({ lake, days }) => days.map((d) => [lake.name, isoOf(d.day), d.pool, d.normal, d.feet])),
    },
    config,
    placeOf: ({ datasetIndex }) => ({ point: panels[Math.floor(datasetIndex / 2)].lake.id }),
    elementsOf: ({ point }) => panels.flatMap(({ lake, days }, k) => (lake.id === point ? [{ datasetIndex: 2 * k, index: days.length - 1 }] : [])),
  };
}

// Each lake's scale of feet behind its line, and today's distance from normal pool after it.
function lakePanels(panels) {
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
      panels.forEach(({ lake, days, words, from, to, axis }) => {
        const last = days[days.length - 1];
        const y = scales[axis].getPixelForValue(last.pool);
        const goal = last.normal === null ? y : scales[axis].getPixelForValue(last.normal);
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(to + 4, y);
        ctx.lineTo(to + 4, goal);
        ctx.stroke();
        const tall = 13 * words.length;
        const start = Math.min(Math.max((y + goal) / 2 - tall / 2, top), bottom - tall);
        ctx.textBaseline = 'top';
        words.forEach((text, k) => {
          ctx.font = TODAY_FONTS[k];
          ctx.fillText(text, to + TODAY_GAP, start + 13 * k);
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
