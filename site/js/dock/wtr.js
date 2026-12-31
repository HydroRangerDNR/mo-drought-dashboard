// Well levels, 30-day trend: is groundwater turning around?
// Statewide: a tide. For each week of the past year, the share of wells that were rising (blue, up from the floor) and
// falling (brown, down from the ceiling) over the 30 days before; the steady ones are the gap between them. The dashed line
// is the share usually rising on that date, because wells rise and fall with the seasons: without it a normal winter
// refill would look like a recovery. Values: dock/wtr.json, computed with the map's own trend rule
// (pipeline/features/g_wells.py); the last week is today's map.
// County: the last 90 days of its featured well in three steps of 30 days, each with its trend line, so a turn shows as a
// change of direction; the last step is the map's trend (dock/wells/<fips>.json).
import { chartConfig, timeScale, dayNumber, shortDay, isoOf, fixed, INK, INK2, GRID, FONT_FAMILY } from './tools.js';
import { parseDay } from '../text.js';

const STEADY = '#5E6B78';      // the map's light gray is too faint for a line and its words
const DOT = '#8FA3B8';
const STEP_DAYS = 30;
const RISING = 2;                // the tide's datasets: 0 and 1 draw the usual share
const FALLING = 3;

export function files(place) {
  return place.statewide ? ['dock/wtr.json'] : ['dock/wtr.json', `dock/wells/${place.fips}.json`];
}

export function build(place, [state, own]) {
  if (own && own.well && own.well.steps.length) {
    return stepsChart(place, own);
  }
  if (!state || !state.weeks.length) {
    return { title: 'Well levels, 30-day trend', empty: 'Groundwater trends are not available today.' };
  }
  return tideChart(place, state, own);
}

const trendColor = (place, name) => (name === 'Steady' ? STEADY : place.meta.trend_classes.find((c) => c.label === name).color);
const feet = (change) => `${fixed(Math.abs(change), Math.abs(change) >= 99.5 ? 0 : 1)} feet`;

// ------------------------------------------------------------------ statewide: the tide
// "early December", "mid-December", "late December".
function partOfMonth(iso) {
  const { month, day } = parseDay(iso);
  const name = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][month];
  return day <= 10 ? `early ${name}` : day <= 20 ? `mid-${name}` : `late ${name}`;
}

function tideTitle({ weeks, rising, falling }) {
  const last = weeks.length - 1;
  const lead = (i) => Math.sign(rising[i] - falling[i]);
  if (!lead(last)) {
    return `As many wells are rising as falling: ${rising[last]} each`;
  }
  let since = last;
  while (since > 0 && lead(since - 1) === lead(last)) {
    since -= 1;
  }
  const word = lead(last) > 0 ? 'rising than falling' : 'falling than rising';
  const now = lead(last) > 0 ? `${rising[last]} to ${falling[last]}` : `${falling[last]} to ${rising[last]}`;
  return since === last ? `This week more wells are ${word}, ${now}`
    : `More wells have been ${word} since ${partOfMonth(weeks[since])}, now ${now}`;
}

function tideChart(place, state, own) {
  const { weeks, rising, steady, falling, usual_rising: usual } = state;
  const last = weeks.length - 1;
  const judged = weeks.map((w, i) => rising[i] + steady[i] + falling[i]);
  const share = (list, i) => (judged[i] ? (100 * list[i]) / judged[i] : null);
  const at = (value) => weeks.map((w, i) => ({ x: dayNumber(w), y: value(i) }));
  const [blue, brown] = ['Rising', 'Falling'].map((name) => trendColor(place, name));
  const line = { type: 'line', pointRadius: 0, pointHoverRadius: 0, borderWidth: 0 };
  const edge = { ...line, pointHoverRadius: 4, pointHoverBackgroundColor: '#FFFFFF', pointHoverBorderColor: INK, pointHoverBorderWidth: 1.5 };
  const usually = at((i) => usual[i]);
  return {
    title: place.statewide || !own ? tideTitle(state)
      : `${place.name} has no ${own.wells ? 'well with daily levels today' : 'monitoring well'}; statewide, ${rising[last]} wells are rising and ${falling[last]} falling`,
    note: 'Share of wells, by their change over the 30 days before. Usual: the past 10 years',
    key: [{ color: blue, text: 'Rising' }, { color: brown, text: 'Falling' },
      ...(usual.some(Number.isFinite) ? [{ color: INK, text: 'Usual share rising', mark: 'dash' }] : [])],
    summary: `Weekly shares of wells rising and falling, ${shortDay(weeks[0])} to ${shortDay(weeks[last])}. Now ${rising[last]} of `
      + `${judged[last]} are rising, ${falling[last]} falling and ${steady[last]} steady. The most rising: ${Math.max(...rising)}; the most falling: ${Math.max(...falling)}.`,
    table: { columns: ['week_to', 'rising', 'steady', 'falling', 'usually_rising_percent'],
      rows: weeks.map((w, i) => [w, rising[i], steady[i], falling[i], usual[i]]) },
    config: chartConfig({
      type: 'line',
      datasets: [
        // the usual share, on a white line so that its dashes show on both colors
        { ...line, data: usually, borderColor: INK, borderWidth: 1.8, borderDash: [5, 4] },
        { ...line, data: usually, borderColor: 'rgba(255, 255, 255, 0.85)', borderWidth: 4 },
        { ...edge, data: at((i) => share(rising, i)), backgroundColor: blue, fill: 'start' },
        { ...edge, data: at((i) => (judged[i] ? 100 - share(falling, i) : null)), backgroundColor: brown, fill: 'end' },
      ],
      x: timeScale(dayNumber(weeks[0]), dayNumber(weeks[last])),
      y: { min: 0, max: 100, ticks: { stepSize: 25, callback: (v) => (v % 50 ? '' : `${v}%`) } },
      padding: { right: place.phone ? 62 : 92 },
      tooltip: {
        filter: (item) => item.datasetIndex === RISING,
        callbacks: {
          title: (items) => (items.length ? `30 days to ${shortDay(weeks[items[0].dataIndex])}` : ''),
          label: ({ dataIndex: i }) => [`${rising[i]} wells rising, ${falling[i]} falling, ${steady[i]} steady`,
            `${Math.round(share(rising, i))}% rising${Number.isFinite(usual[i]) ? `; usual for the date: ${usual[i]}%` : ''}`],
        },
      },
      plugins: [tideWords({ rising, steady, falling, last }, [blue, STEADY, brown], place.phone)],
    }),
  };
}

// Where words fit best inside a filled part: the week around which the part stays thickest over the words' width.
function roomiest(points, base, half, [left, right]) {
  let best = { room: 0 };
  points.filter((p) => p.x - half >= left && p.x + half <= right).forEach((p) => {
    const room = Math.min(...points.filter((q) => Math.abs(q.x - p.x) <= half).map((q) => Math.abs(base - q.y)));
    if (room > best.room) {
      best = { room, x: p.x };
    }
  });
  return best;
}

// The words on the tide: "Rising" and "Falling" inside their parts, and today's counts right of the plot.
function tideWords({ rising, steady, falling, last }, [blue, gray, brown], phone) {
  return {
    id: 'tideWords',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, top, bottom } } = c;
      const tide = c.getDatasetMeta(RISING).data;
      const ceiling = c.getDatasetMeta(FALLING).data;
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      ctx.font = `600 12px ${FONT_FAMILY}`;
      ctx.fillStyle = '#FFFFFF';
      [['↑ Rising', tide, bottom], ['↓ Falling', ceiling, top]].forEach(([text, points, base]) => {
        const { room, x } = roomiest(points, base, ctx.measureText(text).width / 2 + 4, [left, right]);
        if (room >= 16) {
          ctx.fillText(text, x, base + (Math.sign(top - base) || 1) * Math.min(room / 2, 16));
        }
      });
      // today's three counts, each beside its part of the last week
      ctx.textAlign = 'left';
      const a = tide[last].y;
      const b = ceiling[last].y;
      const lines = [[(top + b) / 2, `${falling[last]} falling`, brown], [(a + b) / 2, `${steady[last]} steady`, gray],
        [(a + bottom) / 2, `${rising[last]} rising`, blue]];
      lines.forEach(([y, text, color], i) => {
        // kept a line apart, when a part is thin
        const lowest = bottom - 7 - 14 * (lines.length - 1 - i);
        lines[i][0] = Math.min(lowest, Math.max(y, i ? lines[i - 1][0] + 14 : top + 7));
        ctx.fillStyle = color;
        ctx.fillText(text, right + (phone ? 5 : 8), lines[i][0]);
      });
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ county: three steps of 30 days
function stepsTitle(well) {
  const steps = well.steps;
  const now = steps[steps.length - 1];
  const before = steps.length > 1 ? steps[steps.length - 2] : null;
  const moved = Math.abs(now.change) >= 0.05 ? `${now.change > 0 ? 'up' : 'down'} ${feet(now.change)}` : 'no change';
  if (now.trend === 'Steady') {
    return `The ${well.name} is holding steady: ${moved} in 30 days`;
  }
  const up = now.trend === 'Rising';
  if (before && before.trend === (up ? 'Falling' : 'Rising')) {
    return `The ${well.name} has turned: ${moved} in 30 days, after ${up ? 'falling' : 'rising'} ${feet(before.change)}`;
  }
  return `The ${well.name} ${before && before.trend === now.trend ? 'is still' : 'is'} ${up ? 'rising' : 'falling'}: ${moved} in 30 days`;
}

function stepsChart(place, own) {
  const { well, start, values } = own;
  const last = dayNumber(well.date);
  const first = last - 3 * STEP_DAYS + 1;
  const zero = dayNumber(start);
  const days = Array.from({ length: 3 * STEP_DAYS }, (_, i) => first + i);
  const depth = (day) => (Number.isFinite(values[day - zero]) ? values[day - zero] : null);
  const seen = days.map(depth).filter(Number.isFinite);
  const levels = [...seen, ...well.steps.flatMap((s) => s.line)];
  const pad = Math.max(0.15, (Math.max(...levels) - Math.min(...levels)) * 0.22);     // room for the words on the steps
  const stepOf = (day) => well.steps.find((s) => day >= dayNumber(s.from) && day <= dayNumber(s.to));
  return {
    title: stepsTitle(well),
    note: `${own.wells === 1 ? "The county's only well" : `${Number.isFinite(well.ft) ? 'The lowest for the date' : 'One'} of the county's ${own.wells} wells`}. Steady: under ${fixed(well.threshold)} feet`,
    key: [{ color: DOT, text: 'Water each day, feet below the ground', mark: 'dot' }, { color: INK2, text: '30-day trend', mark: 'line' }],
    summary: `Daily depth to water in the ${well.name}, ${shortDay(isoOf(first))} to ${shortDay(well.date)}, with a trend line for each 30 days: `
      + `${well.steps.map((s) => `${s.trend.toLowerCase()} (${s.change > 0 ? 'up' : 'down'} ${feet(s.change)}) to ${shortDay(s.to)}`).join(', ')}.`,
    table: { columns: ['date', 'depth_ft', 'trend_30_days', 'change_30_days_ft'],
      rows: days.map((d) => [isoOf(d), depth(d), (stepOf(d) || {}).trend ?? '', (stepOf(d) || {}).change ?? '']) },
    placeOf: () => ({ well: well.site_no }),
    config: chartConfig({
      type: 'line',
      datasets: [{ data: days.map((x) => ({ x, y: depth(x) })), showLine: false, pointRadius: place.phone ? 1.6 : 2.4, pointHoverRadius: 5,
        pointBackgroundColor: DOT, pointBorderWidth: 0, pointHoverBackgroundColor: INK, pointHoverBorderWidth: 0 }],
      x: timeScale(first - 0.5, last + 0.5),
      y: {
        reverse: true,         // depth: less water is lower on the chart
        min: Math.min(...levels) - pad,
        max: Math.max(...levels) + pad,
        ticks: { autoSkip: true, maxTicksLimit: 5, includeBounds: false, callback: (v) => `${fixed(v, Number.isInteger(v) ? 0 : 1)} ft` },
      },
      tooltip: {
        filter: (item) => Number.isFinite(item.raw.y),
        callbacks: {
          title: (items) => (items.length ? shortDay(isoOf(items[0].raw.x)) : ''),
          label: ({ raw }) => {
            const step = stepOf(raw.x);
            return [`Water ${fixed(raw.y)} feet below the ground`,
              step ? `${step.trend} over the 30 days to ${shortDay(step.to)}: ${step.change > 0 ? 'up' : 'down'} ${feet(step.change)}` : ''];
          },
        },
      },
      plugins: [stepLines(place, well)],
    }),
  };
}

// The three trend lines with their arrows and feet, and a thin divider between the steps.
function stepLines(place, well) {
  const captions = ['60 to 90 days ago', '30 to 60 days ago', 'Last 30 days'];
  return {
    id: 'stepLines',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { top, bottom }, scales: { x } } = c;
      ctx.save();
      ctx.strokeStyle = GRID;
      well.steps.slice(1).forEach((s) => {
        const at = Math.round(x.getPixelForValue(dayNumber(s.from) - 0.5)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(at, top);
        ctx.lineTo(at, bottom);
        ctx.stroke();
      });
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { top, bottom }, scales: { x, y } } = c;
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      well.steps.forEach((s, i) => {
        const isLast = i === well.steps.length - 1;
        const from = [x.getPixelForValue(dayNumber(s.from)), y.getPixelForValue(s.line[0])];
        const to = [x.getPixelForValue(dayNumber(s.to)), y.getPixelForValue(s.line[1])];
        const color = trendColor(place, s.trend);
        ctx.strokeStyle = color;
        ctx.fillStyle = color;
        ctx.lineWidth = isLast ? 4 : 2.5;
        ctx.beginPath();
        ctx.moveTo(...from);
        ctx.lineTo(...to);
        ctx.stroke();
        const turn = Math.atan2(to[1] - from[1], to[0] - from[0]);
        const size = isLast ? 11 : 8;
        ctx.beginPath();
        [[size * 0.6, 0], [-size * 0.6, -size * 0.6], [-size * 0.6, size * 0.6]].forEach(([dx, dy], n) => {
          const px = to[0] + dx * Math.cos(turn) - dy * Math.sin(turn);
          const py = to[1] + dx * Math.sin(turn) + dy * Math.cos(turn);
          if (n) {
            ctx.lineTo(px, py);
          } else {
            ctx.moveTo(px, py);
          }
        });
        ctx.fill();
        const middle = (from[0] + to[0]) / 2;
        ctx.font = `${isLast ? 600 : 400} 11px ${FONT_FAMILY}`;
        ctx.fillStyle = INK2;
        if (!place.phone && bottom - top > 70) {        // on a phone or a low screen the months say it
          ctx.fillText(captions[captions.length - well.steps.length + i], middle, top + 6);
        }
        // the feet on the side of the line away from the caption, inside the plot
        const words = s.trend === 'Steady' ? 'Steady' : `${s.change > 0 ? '↑' : '↓'} ${feet(s.change)}`;
        const below = (from[1] + to[1]) / 2 + 24 < bottom;
        ctx.font = `600 ${isLast ? 13 : 12}px ${FONT_FAMILY}`;
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)';     // a white edge keeps the words clear of the dots
        ctx.lineWidth = 4;
        ctx.strokeText(words, middle, (from[1] + to[1]) / 2 + (below ? 15 : -15));
        ctx.fillStyle = color;
        ctx.fillText(words, middle, (from[1] + to[1]) / 2 + (below ? 15 : -15));
      });
      ctx.restore();
    },
  };
}
