// Rain forecast, next 7 days: how much, on which day, and is it enough? One time line: the rain of the last 7 days in
// solid columns, the present, then the forecast by day as striped ranges (a forecast is given as "0.5 to 0.75 in", never
// as one number; days 4-5 and 6-7 come as pairs). To the right, the whole week's forecast against the rain of a normal
// week. Hours that no part of the forecast covers, which happens between two forecast runs, get a mark and words, so
// they do not look dry. Values: NWS daily rain, and the NWS Weather Prediction Center's forecast by day (dock/qpf.json,
// pipeline/features/g_rain.py). Statewide the mean of the counties' lows and highs.
import { chartConfig, shortDay, fixed, DAY_MS, AXIS_FONT, FONT_FAMILY, INK, INK2, NAVY } from './tools.js';
import {
  WET, EDGE, CIRCLE_TOP, rainClass, hourOf, hourAndDay, startOf, daySpan, weekday, dryMarks, unknownMarks, plotHeight,
} from './rain-days.js';

export const files = ['dock/qpf.json'];

const INSET = 0.12;                // days left free at each side of a column
const TOTAL_GAP = 0.7;             // days between the last forecast day and the week's total
const TOTAL_ROOM = 2.5;            // days of width for the week's total and its words
const NARROW_TOTAL_ROOM = 3.8;     // the same where a day is narrow: on a phone, a tablet and the printed page
const AXIS_ROOM = 60;              // px beside the days, for the scale
const DATE_GAP = 1;                // px between two dates under the columns, at least (AXIS_ROOM leaves a few more)
const WORDS_ROOM = 30;             // px above the tallest column for its amount and the headings
const STRIPES = `repeating-linear-gradient(135deg, ${EDGE} 0 1.2px, #FFFFFF 1.2px 4px)`;     // for the key

const day = (ms) => ms / DAY_MS;   // a time as days since 1970, the x values of the chart
const dayOf = (ms) => new Date(ms).toISOString().slice(0, 10);

// "Sun, Jan 3" or "Sun-Mon, Jan 3-4": the dates most hours of a part fall on, as part_days in the pipeline names them.
function datesOf(part, short) {
  const first = dayOf(part.start);
  const last = dayOf(part.end - DAY_MS);
  const days = first === last ? shortDay(first)
    : `${shortDay(first)}-${first.slice(0, 7) === last.slice(0, 7) ? Number(last.slice(8)) : shortDay(last)}`;
  return short ? days : `${weekday(first)}${first === last ? '' : `-${weekday(last)}`}, ${days}`;
}

// Whether the dates under the columns keep clear of each other; dayPx: the width of a day. It is measured, because weekdays
// and dates differ in width ("Fri, Jan 1", "Wed-Thu, Jan 27-28"): what has room on one day has none on another.
const ruler = document.createElement('canvas').getContext('2d');
function datesClear(columns, dayPx) {
  ruler.font = `${AXIS_FONT.size}px ${FONT_FAMILY}`;
  const dates = columns.filter((k) => k.label).map((k) => ({ at: ((k.from + k.to) / 2) * dayPx, half: ruler.measureText(k.label).width / 2 }))
    .sort((a, b) => a.at - b.at);
  return dates.every(({ at, half }, i) => !i || at - half >= dates[i - 1].at + dates[i - 1].half + DATE_GAP);
}

// "Tue-Wed is from" or "Sun and later are from": the parts after the gap, which belong to a newer forecast than the others.
function newerDays(parts) {
  const newer = parts.slice(parts.findIndex((p, i) => i && p.start > parts[i - 1].end));
  return newer.length === 1 ? `${datesOf(newer[0]).split(',')[0]} is from` : `${weekday(dayOf(newer[0].start))} and later are from`;
}

// Dates for days too narrow for "Wed, Dec 30": the month at the first day and where one starts, else the bare day. Pairs of
// forecast days get their weekdays, which the title uses, "Sun-Mon 3-4", where there is room.
function shortenDates(columns, dayPx) {
  let month = '';
  const pairs = [];
  columns.filter((k) => k.label).sort((a, b) => a.start - b.start).forEach((k) => {
    const first = dayOf(k.start);
    const last = dayOf(Math.max(k.end - DAY_MS, k.start));
    const named = first.slice(0, 7) === month ? String(Number(first.slice(8))) : shortDay(first);
    month = last.slice(0, 7);
    k.label = first === last ? named : `${named}-${first.slice(0, 7) === month ? Number(last.slice(8)) : shortDay(last)}`;
    if (first !== last) {
      pairs.push({ k, dates: k.label, days: `${weekday(first)}-${weekday(last)}` });
    }
  });
  pairs.forEach(({ k, dates, days }) => { k.label = `${days} ${dates}`; });
  if (!datesClear(columns, dayPx)) {
    pairs.forEach(({ k, dates }) => { k.label = dates; });
  }
}

const isDry = ([, , middle]) => middle < WET;

// A forecast amount: a county's range as the card writes it, statewide "about 0.8 in" as the card's average.
function amountText([low, high, middle], statewide) {
  if (statewide) {
    return middle < 0.05 ? 'under 0.05 in' : `about ${fixed(middle, 1)} in`;
  }
  if (low < WET) {
    return 'less than 0.01 in';
  }
  return high > low ? `${low} to ${high} in` : `${low} in or more`;     // the highest band has no upper end
}

// The same for a narrow column; '' for a statewide amount that would round to zero.
function shortAmount([low, high, middle], statewide) {
  if (statewide) {
    return middle < 0.05 ? '' : `${fixed(middle, 1)} in`;
  }
  return high > low ? `${low}-${high}` : `${low}+ in`;
}

function titleOf(place, week, parts) {
  const range = week.range[place.fips];
  if (isDry(range)) {
    return `Almost no rain is forecast for ${place.name} in the next 7 days`;
  }
  const how = { more: 'More rain than normal', less: 'Less rain than normal', about: 'About normal rain' };
  const [index, mostly] = week.wettest[place.fips] || [];
  const when = parts[index] ? `, ${mostly ? 'most of it' : 'wettest'} ${datesOf(parts[index]).split(',')[0]}` : '';
  return `${how[week.against[place.fips]] || 'Rain'} is forecast for ${place.name}${when}`;
}

// Where the words above a column stand (px): just above it, or above the line of a normal week when that would cross them.
export function wordsBase(columnTop, linePx) {
  const base = columnTop - 3;
  return linePx > base - 13 && linePx < base + 3 ? linePx - 7 : base;
}

function hatch(ctx) {
  const tile = document.createElement('canvas');
  tile.width = 6;
  tile.height = 6;
  const pen = tile.getContext('2d');
  pen.strokeStyle = EDGE;
  pen.lineWidth = 1.2;
  pen.beginPath();
  [[-1, 1, 1, -1], [0, 6, 6, 0], [5, 7, 7, 5]].forEach(([x0, y0, x1, y1]) => {
    pen.moveTo(x0, y0);
    pen.lineTo(x1, y1);
  });
  pen.stroke();
  return ctx.createPattern(tile, 'repeat');
}

// The columns: solid for rain that fell; for a forecast solid up to the low end of its range, striped from there to the
// high end, all in a dashed outline. Then the words above them, the week's total first and then the highest columns:
// words that would run into others or into another column are shortened or left out (the tooltip has every amount).
function drawColumns(columns, normal, meta) {
  return {
    id: 'rainColumns',
    beforeDatasetsDraw(c) {
      const { ctx, scales: { x, y }, chartArea: { top } } = c;
      const ground = y.getPixelForValue(0);
      const lines = hatch(ctx);
      const wet = columns.filter((k) => k.high >= WET && !k.dry);
      const boxes = new Map(wet.map((k) => [k, [x.getPixelForValue(k.from), x.getPixelForValue(k.to),
        Math.min(y.getPixelForValue(k.high), ground - 3), ground]]));
      ctx.save();
      wet.forEach((k) => {
        const [x0, x1, high] = boxes.get(k);
        const low = y.getPixelForValue(k.low);
        ctx.fillStyle = rainClass(meta, k.low)[0];
        ctx.globalAlpha = k.forecast ? 0.6 : 1;     // paler: not measured yet
        ctx.fillRect(x0, low, x1 - x0, ground - low);
        ctx.globalAlpha = 1;
        if (k.forecast) {
          ctx.fillStyle = lines;
          ctx.fillRect(x0, high, x1 - x0, low - high);
          ctx.setLineDash([4, 3]);
        }
        ctx.strokeStyle = EDGE;
        ctx.lineWidth = 1.2;
        ctx.strokeRect(x0, high, x1 - x0, ground - high);
        ctx.setLineDash([]);
      });
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.fillStyle = INK;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      const placed = columns.filter((k) => k.dry || k.missing).map((k) => {     // the marks on the ground line
        const at = x.getPixelForValue((k.from + k.to) / 2);
        return [at - 5, at + 5, ground - CIRCLE_TOP, ground];
      });
      wet.sort((a, b) => Boolean(b.total) - Boolean(a.total) || b.high - a.high).forEach((k) => {
        const [x0, x1, high] = boxes.get(k);
        const base = Math.max(k.total && normal ? wordsBase(high, y.getPixelForValue(normal)) : high - 3, top + 12);
        const others = [...placed, ...wet.filter((o) => o !== k).map((o) => boxes.get(o))];
        for (const text of [k.text, k.short].filter(Boolean)) {
          const half = ctx.measureText(text).width / 2 + 2;
          const box = [(x0 + x1) / 2 - half, (x0 + x1) / 2 + half, base - 11, base];
          if (!others.some((o) => box[0] < o[1] && box[1] > o[0] && box[2] < o[3] && box[3] > o[2])) {
            placed.push(box);
            ctx.fillText(text, (x0 + x1) / 2, base);
            break;
          }
        }
      });
      ctx.restore();
    },
  };
}

// Words over the hours between two parts of the forecast, where there is room for them.
function holeWords(holes) {
  return {
    id: 'forecastHoles',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      ctx.save();
      ctx.font = `10.5px ${FONT_FAMILY}`;
      ctx.fillStyle = INK2;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      holes.filter((k) => ctx.measureText('no daily').width <= x.getPixelForValue(k.to + INSET) - x.getPixelForValue(k.from - INSET))
        .forEach((k) => ['no daily', 'amount'].forEach((line, i) => {
          ctx.fillText(line, x.getPixelForValue((k.from + k.to) / 2), y.getPixelForValue(0) - 27 + 12 * i);
        }));
      ctx.restore();
    },
  };
}

// The present between what fell and what is forecast, with a heading for each, and a normal week across the total.
function drawFrame({ now, first, last, total, normal, phone }) {
  return {
    id: 'rainFrame',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y }, chartArea: { top, bottom, right } } = c;
      const px = (value) => x.getPixelForValue(value);
      ctx.save();
      ctx.textBaseline = 'top';
      ctx.textAlign = 'left';
      ctx.fillStyle = INK2;
      ctx.font = `10.5px ${FONT_FAMILY}`;
      if (first < now) {
        ctx.fillText('Rain that fell', px(first) + 4, top + 2);
      }
      ctx.fillText(phone ? 'Forecast' : 'Forecast, next 7 days', px(now) + 6, top + 2);
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(px(now), top);
      ctx.lineTo(px(now), bottom);
      ctx.stroke();
      ctx.clearRect(px(last) + 1, bottom - 1, px(total.from) - px(last) - 12, 3);   // the total is not on the time line
      if (Number.isFinite(normal)) {
        const at = Math.round(y.getPixelForValue(normal)) + 0.5;
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(px(total.from) - 7, at);
        ctx.lineTo(px(total.to) + 7, at);
        ctx.stroke();
        ctx.fillStyle = INK;
        ctx.font = `600 11px ${FONT_FAMILY}`;
        ctx.textBaseline = 'middle';
        const words = phone ? ['Normal'] : ['Normal week', `${fixed(normal, 2)} in`];
        const middle = Math.min(at, bottom - 7 * words.length);
        words.filter((word) => px(total.to) + 11 + ctx.measureText(word).width <= right + 6)
          .forEach((word, i) => ctx.fillText(word, px(total.to) + 11, middle + 13 * (i - (words.length - 1) / 2)));
      }
      ctx.restore();
    },
  };
}

export function build(place, [file]) {
  const week = file && file.week;
  const range = week && week.range[place.fips];
  if (!range) {
    return { title: `${place.name}: rain forecast for the next 7 days`, empty: 'No rain forecast for this place today.' };
  }
  const { statewide, phone } = place;
  const parts = file.parts.map((p) => ({ start: Date.parse(p.start), end: Date.parse(p.end), range: p.range[place.fips] }));
  const weekStart = Date.parse(week.start);
  const weekEnd = Date.parse(week.end);
  // One column: its place in time, and what it shows.
  const column = (start, end, more) => ({ from: day(start) + INSET, to: day(end) - INSET, start, end, ...more });
  const fellText = (v) => {
    if (v === null) {
      return 'No data yet';
    }
    if (v < WET) {
      return statewide ? 'Almost no rain on average' : 'No rain';
    }
    return `${fixed(v, 2)} in fell${statewide ? ' on average' : ''}`;
  };
  // the days before the forecast starts: a forecast kept from yesterday covers the newest measured day itself
  const fell = (file.rain[place.fips] || []).map((v, i) => column(startOf(file.days[i]), startOf(file.days[i]) + DAY_MS, {
    low: v, high: v, dry: v !== null && v < WET, missing: v === null, text: fixed(v || 0, 2), says: fellText(v),
    label: `${weekday(file.days[i])}, ${shortDay(file.days[i])}`,
  })).filter((k) => k.end <= weekStart);
  const forecast = (amounts, more) => ({ low: amounts[0], high: amounts[1], dry: isDry(amounts), forecast: true,
    text: amountText(amounts, statewide), short: shortAmount(amounts, statewide), says: `Forecast: ${amountText(amounts, statewide)}`, ...more });
  const coming = parts.map((p) => column(p.start, p.end, forecast(p.range, { label: datesOf(p, phone) })));
  const last = Math.max(day(weekEnd), ...parts.map((p) => day(p.end)));
  const total = { from: last + TOTAL_GAP, to: last + TOTAL_GAP + 1, start: weekStart, end: weekEnd,
    ...forecast(range, { total: true, label: phone ? 'Total' : 'All 7 days' }) };
  // Hours between two parts of the forecast, and between the last measured day and the forecast.
  const holeAfter = (k, next, says) => (next && next.start > k.end ? [{ from: day(k.end), to: day(next.start), start: k.end,
    end: next.start, missing: true, low: null, high: null, says, label: phone ? '' : `${weekday(dayOf(k.end))}, ${shortDay(dayOf(k.end))}` }] : []);
  const notByDay = coming.flatMap((k, i) => holeAfter(k, coming[i + 1], 'No amount for these hours alone. The 7-day total includes them'));
  const notYet = fell.length ? holeAfter(fell[fell.length - 1], { start: weekStart }, 'Not measured yet').map((k) => ({ ...k, label: '' })) : [];
  const normal = week.normal[place.fips];
  const first = Math.min(...fell.map((k) => day(k.start)), day(weekStart));
  const dayPx = (room) => (place.width - AXIS_ROOM) / (last - first + TOTAL_GAP + room);
  const narrow = phone || !datesClear([...fell, ...coming, ...notByDay], dayPx(TOTAL_ROOM));
  if (phone) {     // room for a few dates only: the first day, the fourth, and the pairs of forecast days, one or both
    fell.forEach((k, i) => { k.label = { 0: shortDay(file.days[i]), 3: String(Number(file.days[i].slice(8))) }[i] || ''; });
    const pairs = coming.filter((k) => k.end - k.start > DAY_MS);
    coming.forEach((k) => { k.label = k === pairs[0] ? k.label : pairs.includes(k) ? k.label.replace(/^\w+ /, '') : ''; });
    if (!datesClear(coming, dayPx(NARROW_TOTAL_ROOM))) {
      pairs[1].label = '';
    }
  } else if (narrow) {
    shortenDates([...fell, ...coming, ...notByDay], dayPx(NARROW_TOTAL_ROOM));
  }
  const columns = [...fell, ...notYet, ...coming, ...notByDay, total];
  const spanOf = (k) => (k.total ? `Week from ${hourAndDay(weekStart)} to ${hourAndDay(weekEnd)}`
    : k.forecast || k.missing ? `${hourAndDay(k.start)} to ${hourAndDay(k.end)}` : daySpan(dayOf(k.start)));
  const tallest = Math.max(0.5, ...columns.map((k) => k.high || 0), normal || 0);
  const plot = plotHeight(place);
  const hour = hourOf(weekStart);
  return {
    title: titleOf(place, week, parts),
    note: !parts.length ? 'The forecast by day is not available today'
      : notByDay.length ? `${newerDays(parts)} a newer forecast`
        : `A ${fell.length && hourOf(fell[0].start) !== hour ? 'forecast ' : ''}day runs from ${hour} to ${hour}`,
    key: [{ color: STRIPES, text: 'Low to high end of the forecast' },
      { color: '#FFFFFF', text: statewide ? 'Almost no rain' : 'No rain', mark: 'dot' }],
    summary: `Forecast for the 7 days from ${hourAndDay(weekStart)}: ${amountText(range, statewide)}`
      + `${Number.isFinite(normal) ? `; a normal week brings ${fixed(normal, 2)} in` : ''}.`
      + `${coming.map((k, i) => ` ${datesOf(parts[i])}: ${k.text}.`).join('')}`,
    table: { columns: ['from', 'to', 'kind', 'low, in', 'high, in'],
      rows: columns.map((k) => [hourAndDay(k.start), hourAndDay(k.end),
        k.total ? 'forecast, all 7 days' : k.forecast ? 'forecast' : k.missing ? 'no amount' : 'fell', k.low, k.high]) },
    config: chartConfig({
      type: 'scatter',
      datasets: [{     // unseen points in the middle of the columns, for the tooltip (drawColumns draws the columns)
        data: columns.map((k) => ({ x: (k.from + k.to) / 2, y: k.high || 0, k })),
        pointRadius: 0,
        pointHoverRadius: 0,
      }],
      x: {
        type: 'linear',
        min: first,
        max: last + TOTAL_GAP + (narrow ? NARROW_TOTAL_ROOM : TOTAL_ROOM),
        offset: false,
        grid: { display: false },
        afterBuildTicks: (scale) => { scale.ticks = columns.map((k) => ({ value: (k.from + k.to) / 2 })); },
        ticks: { callback: (value, index) => columns[index].label },
      },
      y: {
        min: 0,
        max: tallest * (plot / (plot - Math.min(WORDS_ROOM, plot / 2))),
        ticks: { callback: (v) => `${v} in` },
        afterBuildTicks: (scale) => {
          scale.ticks = [0, tallest >= 2 ? Math.floor(tallest) : tallest >= 1 ? 1 : 0.5].map((value) => ({ value }));
        },
      },
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? spanOf(items[0].raw.k) : ''),
          label: ({ raw: { k } }) => [k.says, ...(k.forecast && statewide && !k.dry
            ? [`Average between ${fixed(k.low, 2)} and ${fixed(k.high, 2)} in`] : []),
          ...(k.total && Number.isFinite(normal) ? [`Normal for this week: ${fixed(normal, 2)} in`] : [])],
        },
      },
      plugins: [
        drawColumns(columns, normal, place.meta),
        dryMarks(columns.filter((k) => k.dry).map((k) => (k.from + k.to) / 2)),
        unknownMarks(columns.filter((k) => k.missing).map((k) => (k.from + k.to) / 2)),
        holeWords(notByDay),
        drawFrame({ now: day(weekStart), first, last, total, normal, phone }),
      ],
    }),
  };
}
