// Soil moisture: which counties are driest, and how dry? A skyline of all 115 counties, one slim column each, from the
// driest county at the left to the wettest at the right. A column is filled by the share of the county's map area in
// each class of the map, driest at the bottom, so the dark block at the left is the driest ground in the state and a
// reader finds any county's place in the line. (There is no soil moisture history in the data, so no chart over time.)
// Values and order: pipeline/features/g_soil.py (dock/soil.json), from the same map cells as the map.
import { chartConfig, pins, plural, textOn, INK, INK2, NAVY, FONT_FAMILY } from './tools.js';

export const files = ['dock/soil.json'];

// The map's classes in the words written inside the skyline, driest first, longest words first (a phone has room for
// the short ones only). The map's legend beside the map has the same colors with their percentiles.
const CLASS_WORDS = [['Driest 5%'], ['5th-10th'], ['10th-20th'], ['20th-30th'], ['Near normal', 'Normal'],
  ['Wetter than normal', 'Wetter']];
const NAME_GAP = 14;                    // px between two county names under the axis
const LABEL = { height: 15, pad: 5 };   // px a class name needs inside its part of the skyline

const sum = (list) => list.reduce((a, b) => a + b, 0);
// "88%": a half goes to the even number, as the pipeline rounds the same share in the cards.
const whole = (value) => `${value % 1 === 0.5 ? 2 * Math.round(value / 2) : Math.round(value)}%`;

// "Callaway County has the 40th driest soil of Missouri's 115 counties". The pipeline counts from the driest county for
// a county that is itself dry, else from the nearer end ("wettest").
function countyTitle(place, rows, row) {
  return `${place.name} ${row.tied ? 'ties for' : 'has'} the ${row.words} soil of Missouri's ${rows.length} counties`;
}

// all, none: how many counties have all of their soil, and none of it, in the driest 10%.
function stateTitle(rows, all, none) {
  if (none === rows.length) {
    return 'No county has soil in its driest 10% for the time of year';
  }
  return all ? `In ${plural(all, 'county', 'counties')} all the soil is in its driest 10%. In ${none}, none is`
    : `${plural(rows.length - none, 'county has', 'counties have')} soil in its driest 10%. In ${none}, none is`;
}

// Brackets over the two ends of the skyline that the statewide title counts: { from, to (columns), words (the longest
// that fits is written) }.
function brackets(list) {
  return {
    id: 'soilBrackets',
    afterDatasetsDraw(c) {
      const { x } = c.scales;
      const { ctx } = c;
      const half = (x.getPixelForValue(1) - x.getPixelForValue(0)) / 2;
      const at = c.chartArea.top - 4;
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      ctx.strokeStyle = INK2;
      ctx.fillStyle = INK;
      list.forEach(({ from, to, words }) => {
        const left = x.getPixelForValue(from) - half;
        const right = x.getPixelForValue(to) + half;
        const text = words.find((w) => ctx.measureText(w).width <= right - left);
        if (!text) {
          return;
        }
        ctx.beginPath();
        ctx.moveTo(left + 0.5, at + 3);
        ctx.lineTo(left + 0.5, at - 0.5);
        ctx.lineTo(right - 0.5, at - 0.5);
        ctx.lineTo(right - 0.5, at + 3);
        ctx.stroke();
        ctx.fillText(text, (left + right) / 2, at - 3);
      });
      ctx.restore();
    },
  };
}

// A frame around the place's own column and the one pointed at in the chart.
function frames(own) {
  return {
    id: 'soilFrames',
    afterDatasetsDraw(c) {
      const { top, bottom } = c.chartArea;
      const { ctx } = c;
      const pointed = c.getActiveElements().slice(0, 1).map((e) => e.index);
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2;
      [own, ...pointed].filter((i) => i >= 0).forEach((i) => {
        const { x, width } = c.getDatasetMeta(0).data[i];
        const half = Math.max(3, width / 2 + 1);
        ctx.strokeRect(x - half, top, 2 * half, bottom - top);
      });
      ctx.restore();
    },
  };
}

// The `span` columns side by side in which class k has the tallest band that crosses all of them, clear of the framed
// column `own` (-1: none): { i (the first column), low, high (percent) }, or null.
function roomiest(rows, k, span, own) {
  let best = null;
  for (let i = 0; i + span <= rows.length; i += 1) {
    if (own >= 0 && own >= i - 1 && own <= i + span) {
      continue;
    }
    const part = rows.slice(i, i + span);
    const low = Math.max(...part.map((r) => sum(r.shares.slice(0, k))));
    const high = Math.min(...part.map((r) => sum(r.shares.slice(0, k + 1))));
    if (high > low && (!best || high - low > best.high - best.low)) {
      best = { i, low, high };
    }
  }
  return best;
}

// The names of the classes, each written once inside its part of the skyline, in the roomiest spot that holds it.
function classNames(rows, classes, own) {
  return {
    id: 'soilClassNames',
    afterDatasetsDraw(c) {
      const { x, y } = c.scales;
      const { ctx } = c;
      const step = x.getPixelForValue(1) - x.getPixelForValue(0);
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 4;
      ctx.lineJoin = 'round';
      classes.forEach(([color], k) => {
        for (const text of CLASS_WORDS[k]) {
          const span = Math.ceil((ctx.measureText(text).width + 2 * LABEL.pad) / step);
          const spot = roomiest(rows, k, span, own);
          if (spot && y.getPixelForValue(spot.low) - y.getPixelForValue(spot.high) >= LABEL.height) {
            const at = [text, x.getPixelForValue(spot.i + (span - 1) / 2), y.getPixelForValue((spot.low + spot.high) / 2)];
            ctx.strokeStyle = color;      // covers the hairlines between the columns behind the letters
            ctx.fillStyle = textOn(color);
            ctx.strokeText(...at);
            ctx.fillText(...at);
            break;
          }
        }
      });
      ctx.restore();
    },
  };
}

// County names under the axis where they fit: the place's own, the two ends, then evenly spaced ones.
function countyNames(names, own) {
  return {
    id: 'soilCountyNames',
    afterDraw(c) {
      const { x } = c.scales;
      const { left, right, bottom } = c.chartArea;
      const { ctx } = c;
      ctx.save();
      ctx.textBaseline = 'top';
      const taken = [];
      const last = names.length - 1;
      const order = [own, 0, last, ...names.keys()].filter((i) => i >= 0);
      order.forEach((i) => {
        ctx.font = `${i === own ? 600 : 400} 11px ${FONT_FAMILY}`;
        const w = ctx.measureText(names[i]).width;
        const at = x.getPixelForValue(i);
        const from = Math.min(Math.max(at - w / 2, left), right - w);
        if (taken.some(([a, b]) => from < b + NAME_GAP && from + w > a - NAME_GAP)) {
          return;
        }
        taken.push([from, from + w]);
        ctx.fillStyle = i === own ? INK : INK2;
        ctx.fillRect(Math.round(at) - 0.5, bottom + 1, 1, 4);
        ctx.fillText(names[i], from, bottom + 5);
      });
      ctx.restore();
    },
  };
}

export function build(place, [soil]) {
  const rows = (soil && soil.counties) || [];
  if (!rows.length) {
    return { title: `${place.name}: soil moisture by county`, empty: 'Soil moisture is not available today.' };
  }
  const classes = place.meta.view_classes.soil;   // the map's own [[color, label], ...]
  const names = rows.map((r) => (place.counties.get(r.fips) || {}).county || r.fips);
  const own = rows.findIndex((r) => r.fips === place.fips);
  const all = rows.filter((r) => r.driest10 === 100).length;
  const none = rows.filter((r) => r.driest10 === 0).length;
  const last = rows.length - 1;
  const ends = none === rows.length ? [] : [
    { from: 0, to: all - 1, words: [`All of the county in the driest 10%: ${all}`, `All: ${all}`] },
    { from: rows.length - none, to: last, words: [`None in the driest 10%: ${none}`, `None: ${none}`] },
  ].filter(({ from, to }) => to >= from);
  return {
    title: own >= 0 ? countyTitle(place, rows, rows[own]) : stateTitle(rows, all, none),
    note: `One column per county, ${none === rows.length ? 'driest to wettest' : 'sorted by its share in the driest 10%'}`,
    summary: `${rows.length} counties from driest (${names[0]}) to wettest (${names[last]}), by the share of each `
      + `in the driest 10% for the date.${own >= 0
        ? ` ${place.name}: ${rows[own].words}, ${whole(rows[own].driest10)} in the driest 10%.` : ''}`,
    table: {
      columns: ['rank, driest first', 'county', 'fips', ...classes.map(([, label]) => `${label}, % of area`)],
      rows: rows.map((r, i) => [r.rank, names[i], r.fips, ...r.shares]),
    },
    placeOf: ({ index }) => ({ fips: rows[index].fips }),
    elementsOf: ({ fips }) => {
      const index = rows.findIndex((r) => r.fips === fips);
      return index < 0 ? [] : [{ datasetIndex: 0, index }];
    },
    config: chartConfig({
      labels: names,
      datasets: classes.map(([color, label], k) => ({
        label,
        data: rows.map((r) => r.shares[k]),
        backgroundColor: color,
        hoverBackgroundColor: color,
        barPercentage: 1,
        categoryPercentage: place.phone ? 1 : 0.9,
      })),
      padding: { top: 20, bottom: 20 },
      x: { stacked: true, ticks: { display: false } },
      y: { stacked: true, min: 0, max: 100, ticks: { stepSize: 50, callback: (v) => `${v}%` } },
      tooltip: {
        filter: (item) => item.raw >= 0.05,
        callbacks: {
          title: ([item]) => (item ? `${names[item.dataIndex]}: ${rows[item.dataIndex].words} of ${rows.length}` : ''),
          label: (item) => `${item.dataset.label}: ${whole(item.raw)}`,
        },
      },
      plugins: [classNames(rows, classes, own), countyNames(names, own), frames(own),
        own >= 0 ? pins([{ value: own, label: `${names[own]}: ${rows[own].words}` }]) : brackets(ends)],
    }),
  };
}
