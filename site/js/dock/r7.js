// Rain, last 7 days: on which days did it rain, and how long has it been dry? One column per day for 30 days in the
// map's blues, the last 7 (the map's days) on a tinted ground, an open circle for a day without rain, and a measured gap
// since the last day that brought 0.25 in or more. Values: NWS daily rain, the map's source
// (dock/r7.json, pipeline/features/g_rain.py); statewide the mean of the counties.
import { chartConfig, bands, dayNumber, plural, shortDay, fixed, FONT_FAMILY, NAVY } from './tools.js';
import {
  WET, GOOD_RAIN, EDGE, CIRCLE_TOP, rainClass, daySpan, dryMarks, unknownMarks, amountLabels, plotHeight, hourOf, startOf,
} from './rain-days.js';

export const files = ['dock/r7.json'];

const WEEK = 7;                    // the map's days: the last 7 columns
const TINT = '#EDF3F9';            // ground of the last 7 days
const LABEL_FROM = 0.1;            // inches: amounts worth a label
const SHORT_SPELL = 3;             // days: a shorter gap since the last good rain is not worth measuring
const LOW_COLUMN = 3.5;            // px: the lowest column, so a day with a trace of rain is not taken for a missing one
const AMOUNT_ROOM = 15;            // px above the tallest column for its amount ...
const HEADING_ROOM = 34;           // ... and for the words "Last 7 days" above that, when it is one of those days

// The gap since the last good rain, drawn at the height of 0.25 in, which no column in it reaches, or just above the dry
// days' circles where that is lower. A gap too narrow for its words is not drawn: alone, the line says nothing.
function dryGap(from, to, texts) {
  return {
    id: 'dryGap',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const x0 = x.getPixelForValue(from) + 3;
      const x1 = x.getPixelForValue(to) - 1;
      const at = Math.round(Math.min(y.getPixelForValue(GOOD_RAIN), y.getPixelForValue(0) - CIRCLE_TOP - 4)) - 0.5;
      ctx.save();
      ctx.font = `600 11.5px ${FONT_FAMILY}`;
      const text = texts.find((words) => ctx.measureText(words).width <= x1 - x0 - 4);
      if (!text) {
        ctx.restore();
        return;
      }
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(x0, at);
      ctx.lineTo(x1, at);
      [x0, x1].forEach((end) => {
        ctx.moveTo(end, at - 4);
        ctx.lineTo(end, at + 4);
      });
      ctx.stroke();
      ctx.fillStyle = NAVY;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      ctx.fillText(text, (x0 + x1) / 2, at - 4);
      ctx.restore();
    },
  };
}

// The title: how many of the 7 days had rain when one of them brought a good rain, else how long it has been without one.
// good: [the last day with 0.25 in or more, whether every day since is known], which can be older than the chart.
function titleOf(place, days, rain, good) {
  const { name, statewide } = place;
  const newest = days[days.length - 1];
  if (!good) {
    return `No day with 0.25 in of rain in ${name} in the last ${days.length} days`;
  }
  const [date, sure] = good;
  const since = dayNumber(newest) - dayNumber(date);
  if (since < WEEK) {
    const week = rain.slice(-WEEK);
    const wet = week.filter((v) => v >= WET).length;
    const most = Math.max(...week.filter(Number.isFinite));
    return `It rained on ${week.every(Number.isFinite) ? '' : 'at least '}${wet} of the last ${WEEK} days in ${name}, `
      + `${wet > 1 ? 'most ' : ''}on ${shortDay(days[days.length - WEEK + week.indexOf(most)])} `
      + `(${fixed(most, 2)} in${statewide ? ' on average' : ''})`;
  }
  if (statewide) {
    return `Missouri's last ${sure ? '' : 'known '}day averaging 0.25 in or more of rain was ${shortDay(date)}`;
  }
  return sure ? `${name} has gone ${since} days without a 0.25 in rain, since ${shortDay(date)}`
    : `${name}'s last known 0.25 in rain was on ${shortDay(date)}`;
}

function daySays(place, file, i, value) {
  if (!Number.isFinite(value)) {
    return ['No data for this day'];
  }
  if (!place.statewide) {
    const state = file.rain['29000'][i];
    return [value < WET ? 'No rain' : `${fixed(value, 2)} in of rain`,
      ...(Number.isFinite(state) ? [`Missouri average: ${fixed(state, 2)} in`] : [])];
  }
  const [wet, good, county, most] = file.spread[i];
  if (!wet) {
    return ['No rain in any county'];
  }
  return [value < WET ? 'Almost no rain on average' : `${fixed(value, 2)} in on average`,
    `Rain in ${plural(wet, 'county', 'counties')}, 0.25 in or more in ${good}`, `Most: ${county}, ${fixed(most, 2)} in`];
}

export function build(place, [file]) {
  const rain = file && file.rain[place.fips];
  const seen = (rain || []).filter(Number.isFinite);
  if (!seen.length) {
    return { title: `${place.name}: daily rain`, empty: 'No daily rain for this place yet.' };
  }
  const { days } = file;
  const count = days.length;
  const last = rain.findLastIndex((v) => v >= GOOD_RAIN);
  const since = count - 1 - last;
  const top = Math.max(0.5, ...seen);
  const plot = plotHeight(place);
  const room = Math.max(...rain.slice(-WEEK)) > 0.6 * top ? Math.min(HEADING_ROOM, plot / 2) : AMOUNT_ROOM;
  const lowest = (LOW_COLUMN * top) / (plot - room);     // inches
  const xs = days.map((d, i) => i + 0.5);
  const is = (test) => xs.filter((x, i) => Number.isFinite(rain[i]) && test(rain[i]));
  const columns = rain.map((v, i) => ({ x: xs[i], from: i + 0.12, to: i + 0.88, y: v || 0 }));
  // the gap is measured when it is long enough and every day in it is known; its amounts are small and give way to its words
  const measured = last >= 0 && since >= SHORT_SPELL && rain.slice(last).every(Number.isFinite);
  const labeled = measured ? columns.slice(0, last + 1) : columns;
  const dryDays = is((v) => v < WET).length;
  const hour = hourOf(startOf(days[count - 1]));
  return {
    title: titleOf(place, days, rain, file.good[place.fips]),
    note: `NWS daily rain, as on the map. A day runs from ${hour} to ${hour}`,
    key: [{ color: '#FFFFFF', text: place.statewide ? 'Almost no rain' : 'No rain', mark: 'dot' }],
    summary: `Daily rain, ${shortDay(days[0])} to ${shortDay(days[count - 1])}: ${plural(dryDays, 'day')} `
      + `${place.statewide ? 'with almost no rain on average' : 'without rain'}, most `
      + `${fixed(Math.max(...seen), 2)} in on ${shortDay(days[rain.indexOf(Math.max(...seen))])}. `
      + `${last < 0 ? 'No day' : 'Last day'} with 0.25 in or more${last < 0 ? '' : `: ${shortDay(days[last])}`}.`,
    table: { columns: ['day, from its morning to the next', 'rain, in'], rows: days.map((d, i) => [d, rain[i]]) },
    config: chartConfig({
      datasets: [{
        data: rain.map((v, i) => ({ x: xs[i], y: v === null ? null : v < WET ? 0 : Math.max(v, lowest), i })),
        backgroundColor: rain.map((v) => rainClass(place.meta, v || 0)[0]),
        hoverBackgroundColor: rain.map((v) => rainClass(place.meta, v || 0)[0]),
        borderColor: EDGE,
        hoverBorderColor: NAVY,
        borderWidth: rain.map((v) => (v >= WET ? 1 : 0)),
        barPercentage: 1,
        categoryPercentage: 0.76,
      }],
      x: {
        type: 'linear',
        min: 0,
        max: count,
        offset: false,
        // "Dec 1" where a month starts and at the first day, the bare day elsewhere; every other or third day when narrow
        afterBuildTicks: (scale) => {
          const every = Math.ceil(34 / (scale.width / count));
          scale.ticks = xs.filter((x, i) => (count - 1 - i) % every === 0).map((value) => ({ value }));
        },
        ticks: {
          callback: (value, index, ticks) => {
            const day = days[Math.floor(value)];
            const before = index ? days[Math.floor(ticks[index - 1].value)] : '';
            return day.slice(0, 7) === before.slice(0, 7) ? String(Number(day.slice(8))) : shortDay(day);
          },
        },
      },
      y: {
        min: 0,
        max: top * (plot / (plot - room)),
        ticks: { callback: (v) => (v === 0 ? '0 in' : `${v} in`) },
        afterBuildTicks: (scale) => {
          scale.ticks = [0, top >= 3 ? Math.floor(top) : top >= 1 ? 1 : 0.5].map((value) => ({ value }));
        },
      },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? daySpan(days[items[0].raw.i]) : ''),
          label: (item) => daySays(place, file, item.raw.i, rain[item.raw.i]),
        },
      },
      plugins: [
        bands([{ from: count - WEEK, to: count, color: TINT, label: `Last 7 days${place.phone ? '' : ' (the map)'}` }], 'x'),
        dryMarks(is((v) => v < WET)),
        unknownMarks(xs.filter((x, i) => !Number.isFinite(rain[i]))),
        ...(measured ? [dryGap(last + 1, count, [
          place.statewide ? `${since} days averaging less than 0.25 in` : `${since} days without a 0.25 in rain`, `${since} days`])] : []),
        amountLabels(labeled.filter((k) => k.y >= LABEL_FROM).map((k) => ({ ...k, text: fixed(k.y, 2) })), columns),
      ],
    }),
  };
}
