// Well levels, 30-day trend: is groundwater turning around?
// Statewide: a tide. For each week of the past year, the share of wells that were rising (blue, up from the floor) and
// falling (brown, down from the ceiling) over the 30 days before; the steady ones are the gap between them. The dashed line
// is the share usually rising on that date, because wells rise and fall with the seasons: without it a normal winter
// refill would look like a recovery. Values: dock/wtr.json, computed with the map's own trend rule
// (pipeline/features/g_wells.py); the last week is today's map.
// County: the last 90 days of its featured well in three steps of 30 days, each with an arrow, so a turn shows as a change
// of direction (dock/wells/<fips>.json). An arrow has the color of the map's trend class, which comes from the slope of all
// 30 days. Its ends and its feet are measured: from the average of the first 3 days to that of the last 3. Where the water
// jumped the two can point different ways; such a step is gray and its words say both.
import { chartConfig, timeScale, dayNumber, shortDay, isoOf, fixed, plural, INK, INK2, GRID, FONT_FAMILY } from './tools.js';
import { parseDay } from '../text.js';
import { depthAxis, feet, levelsEnd, longDay, moreWater, thatFits, whichWell } from './wlvl.js';

const STEADY = '#5E6B78';      // the map's light gray is too faint for a line and its words
const DOT = '#8FA3B8';
const STEP_DAYS = 30;
const LEAP = 20;                 // wells more or fewer rising (or falling) than a week ago that the title speaks of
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
    return { title: 'Well levels, 30-day trend', empty: 'The trends of the past weeks are not available today.' };
  }
  return tideChart(place, state, own);
}

const trendColor = (place, name) => (name === 'Steady' ? STEADY : place.meta.trend_classes.find((c) => c.label === name).color);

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
  const up = `${plural(rising[last], 'well')} ${rising[last] === 1 ? 'is' : 'are'} rising`;
  // each week looks back 30 days, so a large step from one week to the next is a turn in the last few days
  if (last > 0 && Math.max(...[rising, falling].map((list) => Math.abs(list[last] - list[last - 1]))) >= LEAP) {
    return `${up} and ${falling[last]} falling; a week ago it was ${rising[last - 1]} and ${falling[last - 1]}`;
  }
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
    : `More wells have been ${word} since ${since ? '' : 'at least '}${partOfMonth(weeks[since])}, now ${now}`;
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
      : `${own.wells ? `No daily levels today in ${place.name}` : `${place.name} has no monitoring well`}; statewide, ${plural(rising[last], 'well')} ${rising[last] === 1 ? 'is' : 'are'} rising and ${falling[last]} falling`,
    note: 'Share of wells, by 30-day trend',
    key: [{ color: blue, text: 'Rising' }, { color: brown, text: 'Falling' },
      ...(usual.some(Number.isFinite) ? [{ color: INK, text: `Usual share rising${place.phone ? '' : ', past 10 years'}`, mark: 'dash' }] : [])],
    summary: `Weekly shares of wells rising and falling, ${longDay(weeks[0])} to ${longDay(weeks[last])}. Now ${rising[last]} of `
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
          label: ({ dataIndex: i }) => [`${plural(rising[i], 'well')} rising, ${falling[i]} falling, ${steady[i]} steady`,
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
const hasFeet = (step) => step.trend !== 'Steady' && !step.mixed && Number.isFinite(step.change);
const ended = (step) => (step.change ? `${feet(step.change)} ${step.change > 0 ? 'higher' : 'lower'}` : 'where it began');

// What a step's label and tooltip say: "↑ 10.1 feet", "Steady", "Falling, but ended 0.4 feet higher", or the class alone
// when the levels at one end are missing.
function stepWords(step) {
  if (step.mixed) {
    return `${step.trend}, but ended ${ended(step)}`;
  }
  return hasFeet(step) ? `${step.change > 0 ? '↑' : '↓'} ${feet(step.change)}` : step.trend;
}

// How many steps ago a step ended: 0 for the last 30 days. (A step with too few levels is not in the file.)
const stepsAgo = (step, well) => Math.round((dayNumber(well.date) - dayNumber(step.to)) / STEP_DAYS);

function stepsTitle(well) {
  const { name, steps } = well;
  const now = steps.find((s) => stepsAgo(s, well) === 0);
  const before = steps.find((s) => stepsAgo(s, well) === 1 && hasFeet(s));
  if (!now) {
    return thatFits(`The ${name} has too few daily levels for a 30-day trend`, `The ${name} has too few daily levels for a trend`);
  }
  const after = before ? `after ${before.trend.toLowerCase()} ${feet(before.change)}` : '';
  if (now.mixed) {
    return thatFits(`The ${name}'s trend is ${now.trend.toLowerCase()}, but it ended the 30 days ${ended(now)}`,
      `${name}: ${now.trend.toLowerCase()} trend, but ended ${ended(now)}`);
  }
  if (now.trend === 'Steady') {
    const held = `The ${name} held steady for 30 days`;
    return after ? thatFits(`${held}, ${after} in the 30 before`, held) : held;
  }
  const word = now.trend.toLowerCase();
  if (!hasFeet(now)) {
    return `The ${name} is ${word}, by its last 30 days`;
  }
  const moved = `${now.change > 0 ? 'up' : 'down'} ${feet(now.change)} in 30 days`;
  if (before && before.trend !== now.trend) {
    return thatFits(`The ${name} has turned: ${moved}, ${after}`, `The ${name} has turned: ${moved}`, `${name}: ${moved}`);
  }
  return thatFits(`The ${name} is ${before ? 'still ' : ''}${word}: ${moved}`, `The ${name} is ${word}: ${moved}`, `${name}: ${moved}`);
}

function stepsChart(place, own) {
  const { well, start, values } = own;
  const { steps } = well;
  const last = dayNumber(well.date);
  const first = last - 3 * STEP_DAYS + 1;
  const zero = dayNumber(start);
  const days = Array.from({ length: 3 * STEP_DAYS }, (_, i) => first + i);
  const depth = (day) => (Number.isFinite(values[day - zero]) ? values[day - zero] : null);
  const levels = days.map(depth).filter(Number.isFinite);
  const stepOf = (day) => steps.find((s) => day >= dayNumber(s.from) && day <= dayNumber(s.to));
  return {
    title: stepsTitle(well),
    note: levelsEnd(well) || whichWell(own, place.width),
    key: [{ color: DOT, text: 'Water each day, feet below the ground', mark: 'dot' }, { color: INK2, text: '30-day change', mark: 'line' }],
    summary: `Daily depth to water in the ${well.name}, ${longDay(isoOf(first))} to ${longDay(well.date)}, with an arrow for each 30 days: `
      + `${steps.map((s) => `${hasFeet(s) ? `${s.trend.toLowerCase()}, ${s.change > 0 ? 'up' : 'down'} ${feet(s.change)}` : stepWords(s).toLowerCase()} to ${shortDay(s.to)}`).join('; ')}.`,
    table: { columns: ['date', 'depth_ft', 'trend_30_days', 'change_30_days_ft'],
      rows: days.map((d) => [isoOf(d), depth(d), (stepOf(d) || {}).trend ?? '', (stepOf(d) || {}).change ?? '']) },
    placeOf: () => ({ well: well.site_no }),
    config: chartConfig({
      type: 'line',
      datasets: [{ data: days.map((x) => ({ x, y: depth(x) })), showLine: false, pointRadius: place.phone ? 1.6 : 2.4, pointHoverRadius: 5,
        pointBackgroundColor: DOT, pointBorderWidth: 0, pointHoverBackgroundColor: INK, pointHoverBorderWidth: 0 }],
      x: timeScale(first - 0.5, last + 0.5),
      y: depthAxis(levels, 0.28, 0.28),
      tooltip: {
        filter: (item) => Number.isFinite(item.raw.y),
        callbacks: {
          title: (items) => (items.length ? shortDay(isoOf(items[0].raw.x)) : ''),
          label: ({ raw }) => {
            const step = stepOf(raw.x);
            return [`Water ${fixed(raw.y)} feet below the ground`, ...(step ? tipLines(step, well.threshold) : [])];
          },
        },
      },
      plugins: [stepArrows(place, well), moreWater()],
    }),
  };
}

function tipLines(step, threshold) {
  const span = `over the 30 days to ${shortDay(step.to)}`;
  if (hasFeet(step)) {
    return [`${step.change > 0 ? 'Up' : 'Down'} ${feet(step.change)} ${span}`, 'Average of the last 3 days against the first 3'];
  }
  return [step.mixed ? `${step.trend} trend ${span}, but it ended ${ended(step)}` : `${step.trend} ${span}`,
    step.trend === 'Steady' && threshold ? `Counts as steady: a trend under ${feet(threshold)} in 30 days` : ''];
}

// Each step's arrow with its words, and a thin divider between the steps.
function stepArrows(place, well) {
  const { steps } = well;
  const captions = ['Last 30 days', '30 to 60 days ago', '60 to 90 days ago'];
  return {
    id: 'stepArrows',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { top, bottom }, scales: { x } } = c;
      ctx.save();
      ctx.strokeStyle = GRID;
      steps.slice(1).forEach((s) => {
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
      const dots = c.getDatasetMeta(0).data.filter((dot) => Number.isFinite(dot.y));
      const captioned = !place.phone && bottom - top > 70;        // on a phone or a low screen the months say it
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      steps.forEach((s, i) => {
        const isLast = stepsAgo(s, well) === 0;
        const color = s.mixed ? STEADY : trendColor(place, s.trend);
        const middle = x.getPixelForValue((dayNumber(s.from) + dayNumber(s.to)) / 2);
        let level = (top + bottom) / 2;
        let slope = 0;
        if (Number.isFinite(s.change)) {
          // from the middle day of the first 3 to the middle day of the last 3
          const from = [x.getPixelForValue(dayNumber(s.from) + 1), y.getPixelForValue(s.start)];
          const to = [x.getPixelForValue(dayNumber(s.to) - 1), y.getPixelForValue(s.stop)];
          drawArrow(ctx, from, to, color, isLast ? 4 : 2.5);
          level = (from[1] + to[1]) / 2;
          slope = Math.abs((to[1] - from[1]) / (to[0] - from[0]));
        }
        if (captioned) {
          ctx.font = `${isLast ? 600 : 400} 11px ${FONT_FAMILY}`;
          ctx.fillStyle = INK2;
          // (the first one starts after "More water", on the printed page too)
          const caption = captions[stepsAgo(s, well)];
          ctx.fillText(caption, i ? middle : Math.max(middle, c.chartArea.left + 92 + ctx.measureText(caption).width / 2), top + 6);
        }
        // the words above or below the arrow, where they hide fewer of the days, clear of the caption (on a phone, of the
        // "More water" of the first step), on white so that the dots do not show through
        ctx.font = `600 ${isLast ? 13 : 12}px ${FONT_FAMILY}`;
        const words = s.mixed && place.phone ? 'Mixed' : stepWords(s);
        const half = ctx.measureText(words).width / 2 + 4;
        const away = (isLast ? 14 : 12) + slope * half * 0.8;       // a steep arrow needs more room beside the words
        const hidden = (at) => dots.filter((dot) => Math.abs(dot.x - middle) <= half + 2 && Math.abs(dot.y - at) <= 9).length;
        const spots = [level + away, level - away].filter((at) => at - 7 >= top + (captioned || (place.phone && !i) ? 13 : 0) && at + 7 <= bottom);
        const at = spots.sort((a, b) => hidden(a) - hidden(b))[0] ?? level;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(middle - half, at - 7, 2 * half, 14);
        ctx.fillStyle = color;
        ctx.fillText(words, middle, at);
      });
      ctx.restore();
    },
  };
}

function drawArrow(ctx, from, to, color, width) {
  const turn = Math.atan2(to[1] - from[1], to[0] - from[0]);
  const size = width * 1.7 + 4;
  ctx.strokeStyle = color;
  ctx.fillStyle = color;
  ctx.lineWidth = width;
  ctx.beginPath();
  ctx.moveTo(...from);
  ctx.lineTo(...to);
  ctx.stroke();
  ctx.beginPath();
  [[size * 0.6, 0], [-size * 0.6, -size * 0.6], [-size * 0.6, size * 0.6]].forEach(([dx, dy]) => {
    ctx.lineTo(to[0] + dx * Math.cos(turn) - dy * Math.sin(turn), to[1] + dx * Math.sin(turn) + dy * Math.cos(turn));
  });
  ctx.fill();
}
