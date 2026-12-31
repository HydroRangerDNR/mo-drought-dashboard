// Rain forecast, next 7 days: how much, on which day, and is it enough? One time line: the rain of the last 7 days in
// solid columns, the present, then the forecast by day as hatched ranges (a forecast is given as "0.5 to 0.75 in", never
// as one number; days 4-5 and 6-7 come as pairs). To the right, the whole week's forecast against the rain of a normal
// week. Values: NWS daily rain, and the NWS Weather Prediction Center's forecast by day (dock/qpf.json,
// pipeline/features/g_rain.py). Statewide the mean of the counties' lows and highs.
import { chartConfig, shortDay, fixed, DAY_MS, FONT_FAMILY, INK, INK2, NAVY } from './tools.js';
import { WET, EDGE, rainClass, hourAndDay, startOf, daySpan, weekday, dryMarks } from './rain-days.js';

export const files = ['dock/qpf.json'];

const COLUMN = 0.76;               // share of its days a column fills
const TOTAL_GAP = 0.7;             // days between the last forecast day and the week's total
const TOTAL_ROOM = 2.5;            // days of width for the week's total and its words
const PHONE_TOTAL_ROOM = 3.8;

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

function titleOf(place, week, parts) {
  const range = week.range[place.fips];
  if (isDry(range)) {
    return `Almost no rain is forecast for ${place.name} in the next 7 days`;
  }
  const how = { more: 'More rain than in a normal week', less: 'Less rain than in a normal week', about: 'About a normal week of rain' };
  const [index, mostly] = week.wettest[place.fips] || [];
  const when = parts[index] ? `, ${mostly ? 'mostly' : 'wettest'} ${datesOf(parts[index]).split(',')[0]}` : '';
  return `${how[week.against[place.fips]] || 'Rain'} is forecast for ${place.name}${when}`;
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

// The columns: solid for rain that fell; for a forecast solid up to the low end of its range, hatched from there to the
// high end, all in a dashed outline. Then the words above them.
function drawColumns(columns, meta) {
  return {
    id: 'rainColumns',
    beforeDatasetsDraw(c) {
      const { ctx, scales: { x, y }, chartArea: { top } } = c;
      const ground = y.getPixelForValue(0);
      const lines = hatch(ctx);
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      columns.filter((k) => !k.dry).forEach((k) => {
        const x0 = x.getPixelForValue(k.from);
        const wide = x.getPixelForValue(k.to) - x0;
        const low = y.getPixelForValue(k.low);
        const high = Math.min(y.getPixelForValue(k.high), ground - 3);
        ctx.fillStyle = rainClass(meta, k.low)[0];
        ctx.globalAlpha = k.forecast ? 0.6 : 1;     // paler: not measured yet
        ctx.fillRect(x0, low, wide, ground - low);
        ctx.globalAlpha = 1;
        if (k.forecast) {
          ctx.fillStyle = lines;
          ctx.fillRect(x0, high, wide, low - high);
          ctx.setLineDash([4, 3]);
        }
        ctx.strokeStyle = EDGE;
        ctx.lineWidth = 1.2;
        ctx.strokeRect(x0, high, wide, ground - high);
        ctx.setLineDash([]);
        ctx.fillStyle = INK;
        if (k.text && ctx.measureText(k.text).width <= x.getPixelForValue(k.from + k.room) - x0) {
          ctx.fillText(k.text, x0 + wide / 2, Math.max(high - 3, top + 12));
        }
      });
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
        ctx.fillText(phone ? 'Rain that fell' : 'Last 7 days: rain that fell', px(first) + 4, top + 2);
      }
      ctx.fillText(phone ? 'Forecast' : 'Next 7 days: forecast', px(now) + 6, top + 2);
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
  const rain = file.rain[place.fips] || [];
  const weekStart = startOf(week.first);
  const now = rain.length ? startOf(file.days[file.days.length - 1]) + DAY_MS : weekStart;
  const inset = (1 - COLUMN) / 2;
  // One column: its place in time, the days of width it has for its words, and what it shows.
  const column = (start, end, more) => ({
    from: day(start) + inset, to: day(end) - inset, room: day(end) - day(start), start, end, ...more,
  });
  const fellText = (v) => {
    if (v === null) {
      return 'No data yet';
    }
    if (v < WET) {
      return statewide ? 'Almost no rain on average' : 'No rain';
    }
    return `${fixed(v, 2)} in fell${statewide ? ' on average' : ''}`;
  };
  const fell = rain.map((v, i) => column(startOf(file.days[i]), startOf(file.days[i]) + DAY_MS, {
    low: v, high: v, dry: !(v >= WET), missing: v === null, text: fixed(v || 0, 2), says: fellText(v),
    label: `${weekday(file.days[i])}, ${shortDay(file.days[i])}`,
  }));
  const coming = parts.map((p) => column(p.start, p.end, {
    low: p.range[0], high: p.range[1], dry: isDry(p.range), forecast: true, text: amountText(p.range, statewide),
    says: `Forecast: ${amountText(p.range, statewide)}`, label: datesOf(p, phone),
  }));
  const last = Math.max(day(weekStart) + 7, ...parts.map((p) => day(p.end)));
  const total = {
    from: last + TOTAL_GAP, to: last + TOTAL_GAP + 1, room: 2, low: range[0], high: range[1], dry: isDry(range), forecast: true,
    text: amountText(range, statewide), says: `Forecast: ${amountText(range, statewide)}`, label: phone ? 'Total' : 'All 7 days',
  };
  const columns = [...fell, ...coming, total];
  const normal = week.normal[place.fips];
  if (phone) {     // room for a few dates only: the first day, the fourth, and the pairs of forecast days
    fell.forEach((k, i) => { k.label = { 0: shortDay(file.days[i]), 3: String(Number(file.days[i].slice(8))) }[i] || ''; });
    const pairs = coming.filter((k) => k.room > 1);
    coming.forEach((k) => { k.label = k === pairs[0] ? k.label : k.room > 1 ? k.label.replace(/^\w+ /, '') : ''; });
  }
  const first = Math.min(day(now), ...fell.map((k) => day(k.start)), day(weekStart));
  const whole = parts.every((p, i) => p.start === (i ? parts[i - 1].end : weekStart));
  const spanOf = (k) => (k === total ? `Week from ${hourAndDay(weekStart)} to ${hourAndDay(weekStart + 7 * DAY_MS)}`
    : k.forecast ? `${hourAndDay(k.start)} to ${hourAndDay(k.end)}` : daySpan(dayOf(k.start)));
  return {
    title: titleOf(place, week, parts),
    note: !parts.length ? 'The forecast by day is not available today'
      : `Stripes: low to high end of the forecast. ${whole ? 'Days run 6 AM to 6 AM' : 'Last days: a newer forecast'}`,
    summary: `Forecast for the 7 days from ${hourAndDay(weekStart)}: ${amountText(range, statewide)}`
      + `${Number.isFinite(normal) ? `; a normal week brings ${fixed(normal, 2)} in` : ''}. `
      + `${coming.map((k, i) => `${datesOf(parts[i])}: ${k.text}`).join('. ')}.`,
    table: { columns: ['from', 'to', 'kind', 'low, in', 'high, in'],
      rows: columns.map((k) => [hourAndDay(k.start || weekStart), hourAndDay(k.end || weekStart + 7 * DAY_MS),
        k === total ? 'forecast, all 7 days' : k.forecast ? 'forecast' : 'fell', k.low, k.high]) },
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
        max: last + TOTAL_GAP + (phone ? PHONE_TOTAL_ROOM : TOTAL_ROOM),
        offset: false,
        grid: { display: false },
        afterBuildTicks: (scale) => { scale.ticks = columns.map((k) => ({ value: (k.from + k.to) / 2 })); },
        ticks: { callback: (value, index) => columns[index].label },
      },
      y: {
        min: 0,
        max: Math.max(0.5, ...columns.map((k) => k.high || 0), normal || 0) * 1.35,     // room for the words above
        ticks: { callback: (v) => `${v} in` },
        afterBuildTicks: (scale) => {
          const top = Math.max(0.5, ...columns.map((k) => k.high || 0));
          scale.ticks = [0, top >= 2 ? Math.floor(top) : top >= 1 ? 1 : 0.5].map((value) => ({ value }));
        },
      },
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? spanOf(items[0].raw.k) : ''),
          label: ({ raw: { k } }) => [k.says, ...(k.forecast && statewide && !k.dry
            ? [`Average between ${fixed(k.low, 2)} and ${fixed(k.high, 2)} in`] : []),
          ...(k === total && Number.isFinite(normal) ? [`Normal for this week: ${fixed(normal, 2)} in`] : [])],
        },
      },
      plugins: [
        drawColumns(columns, place.meta),
        dryMarks(columns.filter((k) => k.dry && !k.missing).map((k) => (k.from + k.to) / 2)),
        drawFrame({ now: day(now), first, last, total, normal, phone }),
      ],
    }),
  };
}
