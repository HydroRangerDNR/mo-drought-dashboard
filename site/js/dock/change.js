// Better or worse (the mode of js/features/change.js): when did counties get better or worse? Statewide, a spike for
// each weekly Drought Monitor map: up for the counties whose category improved since the map of the week before, down
// for those that got worse, so the turning points stand out. For a county, its own category as a staircase through the
// year. The time since the start week the reader picked, which is what the map compares, is shaded under a bracket.
// A click on a week makes it the start week. All from data/dm_weekly.json, with the card's own 10% rule.
import { extraParam } from '../state.js';
import { dayText } from '../text.js';
import {
  chartConfig, timeScale, dayNumber, shortDay, textOn, FONT_FAMILY, GRID, INK, INK2, NAVY,
} from './tools.js';

export const files = ['dm_weekly.json'];

// ------------------------------------------------------------------ shared with features/change.js
export const START_PARAM = 'change';          // the start week in the page address
export const PICK_EVENT = 'dd:change-start';  // a week picked in the chart, for the mode: { detail: { week } }
const DEFAULT_WEEKS_BACK = 4;

// The weekly file without the weeks that have no category for any county: when the county statistics are late, the
// newest week has only statewide numbers, and the mode then compares up to the week before.
export function knownWeeks(weekly) {
  const lists = Object.entries(weekly.county_worst);
  const known = weekly.weeks.map((week, i) => i).filter((i) => lists.some(([, values]) => Number.isInteger(values[i])));
  const pick = (values) => known.map((i) => values[i]);
  return { ...weekly, weeks: pick(weekly.weeks), county_worst: Object.fromEntries(lists.map(([fips, values]) => [fips, pick(values)])) };
}

// How many weeks before the latest map a week is.
export function weeksBack(weeks, index) {
  return Math.round((dayNumber(weeks[weeks.length - 1]) - dayNumber(weeks[index])) / 7);
}

// The index of the week that many weeks back (the first one when the file does not go back that far).
export function indexBack(weeks, back) {
  return Math.max(0, weeks.findLastIndex((week, i) => weeksBack(weeks, i) >= back));
}

// The index of the start week: the week named (in the file and not the latest one), else 4 weeks back.
export function startIndexOf(weeks, date) {
  const i = weeks.indexOf(date);
  return i >= 0 && i < weeks.length - 1 ? i : indexBack(weeks, DEFAULT_WEEKS_BACK);
}

// A county's worst category in a week: -1 for no drought (not even abnormally dry), 0 to 4 for D0 to D4, null when the
// week has no value for the county.
export function categoryAt(weekly, fips, index) {
  const value = weekly.county_worst[fips][index];
  return Number.isInteger(value) ? value : null;
}

// Categories a county moved between two weeks: negative is better, positive is worse, null when a week has no value.
export function stepsBetween(weekly, fips, before, after) {
  const [then, now] = [categoryAt(weekly, fips, before), categoryAt(weekly, fips, after)];
  return then === null || now === null ? null : now - then;
}

// ------------------------------------------------------------------ dates
// The 12 months reach into another year for most of the year, so a date outside the latest map's year has its year.
function dated(weeks, iso) {
  return iso.slice(0, 4) === weeks[weeks.length - 1].slice(0, 4) ? shortDay(iso) : dayText(iso);
}

// Two dates in one sentence: "Dec 1" and "Dec 29", or "Jan 20, 2026" and "Jan 12, 2027".
function datedPair(weeks, from, to) {
  return from.slice(0, 4) === to.slice(0, 4) ? [shortDay(from), dated(weeks, to)] : [dayText(from), dayText(to)];
}

// ------------------------------------------------------------------ looks
// Two of the map's colors in this mode for each side: the lighter one fills a spike, the darker one draws its edge.
const BETTER = { name: '▲ Better', fill: '#80CDC1', edge: '#01665E', text: '#01665E' };
const WORSE = { name: '▼ Worse', fill: '#DFC27D', edge: '#A6611A', text: '#8A4F12' };
const SINCE = '#EAEEF4';       // the shading of the time the map compares
const NAMES = { state: 76, county: 134, countyPhone: 44 };   // px left of the plot
const SHORT = 110;             // px: in a lower chart the names of the categories are smaller
const UNDER = 34;              // px of the chart's height that is not plot (the dates and the space around)
const TIP = 5;                 // px over the tallest spike, for half the number beside its tip
const CLEAR = 16;              // px: a number keeps this far from the tip of a spike under it, or it would seem to be its
const PEAK_LEAST = 15;         // counties: smaller spikes get no number
const PEAKS = { page: 3, phone: 2 };   // numbers on each side
const LAST_WEEKS = 8;          // the weeks the title counts when there was no clear turn
const TURN_WEEKS = 2;          // the title names a turn when at least this many weeks since went the new way
const TURN_COUNTIES = 10;      // and at least this many counties did, twice as many as went the other way
// A mouse picks a start week with a click; a finger's tap shows a week's numbers, and the card has the week list.
const CAN_POINT = window.matchMedia('(hover: hover)').matches;

function pickWeek(week) {
  window.dispatchEvent(new CustomEvent(PICK_EVENT, { detail: { week } }));
}

// Marks the time the map compares: shaded, with a bracket along the top from the start week to the latest map.
function comparedTime(from, to) {
  return {
    id: 'changeCompared',
    beforeDraw(c) {
      const { ctx, chartArea: { left, right, top, bottom }, scales: { x } } = c;
      const [a, b] = [Math.max(left, x.getPixelForValue(from)), Math.min(right, x.getPixelForValue(to))];
      ctx.save();
      ctx.fillStyle = SINCE;
      ctx.fillRect(a, top, b - a, bottom - top);
      ctx.fillStyle = NAVY;
      ctx.fillRect(a, top - 3, b - a, 3);
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { top, bottom }, scales: { x } } = c;
      ctx.save();
      ctx.fillStyle = NAVY;
      ctx.fillRect(x.getPixelForValue(from) - 0.75, top - 3, 1.5, bottom - top + 3);
      ctx.restore();
    },
  };
}

function comparedKey(weeks, start) {
  const [from, to] = datedPair(weeks, weeks[start], weeks[weeks.length - 1]);
  return [{ color: NAVY, mark: 'line', text: `The map compares ${from} with ${to}` }];
}

// ------------------------------------------------------------------ statewide: the spikes
const countiesOf = (n) => `${n || 'no'} ${n < 2 ? 'county' : 'counties'}`;

// How many counties are in a better and in a worse category at one week than at an earlier one.
function compare(weekly, before, after) {
  const steps = Object.keys(weekly.county_worst).map((f) => stepsBetween(weekly, f, before, after));   // null counts as neither
  return { better: steps.filter((s) => s < 0).length, worse: steps.filter((s) => s > 0).length };
}

// "The turn came in the week to Dec 1: drought has eased since", when the latest weeks all went one way after a week
// that went the other; else how many of the last weeks were better or worse. No count of counties: the card counts them
// from the start week the reader picked, and a second count from another week would seem to disagree.
function stateTitle(weekly, spikes) {
  const net = spikes.map((s) => Math.sign(s.better - s.worse));
  const way = net.findLast((s) => s) || 0;
  const before = net.lastIndexOf(-way);                       // the last week that went the other way
  const run = net.map((s, i) => (i > before && s ? i : -1)).filter((i) => i >= 0);   // the weeks since that moved
  if (way && before >= 0 && run.length >= TURN_WEEKS) {
    const since = compare(weekly, run[0], weekly.weeks.length - 1);
    const [most, few] = way > 0 ? [since.better, since.worse] : [since.worse, since.better];
    if (most >= TURN_COUNTIES && most >= 2 * few) {
      return `The turn came in the week to ${dated(weekly.weeks, spikes[run[0]].week)}: drought has ${way > 0 ? 'eased' : 'worsened'} since`;
    }
  }
  const recent = net.slice(-LAST_WEEKS);
  const [up, down] = [1, -1].map((s) => recent.filter((n) => n === s).length);
  if (!spikes.slice(-LAST_WEEKS).some((s) => s.better || s.worse)) {
    return `No county has changed category in the last ${recent.length} weeks`;
  }
  if (up === down) {
    return `No clear direction: better in ${up} and worse in ${down} of the last ${recent.length} weeks`;
  }
  return up > down ? `More counties improved than got worse in ${up} of the last ${recent.length} weeks`
    : `More counties got worse than improved in ${down} of the last ${recent.length} weeks`;
}

// Draws the spikes: each fills the week between two maps, its tip at the number of counties.
function drawSpikes(spikes) {
  return {
    id: 'changeSpikes',
    beforeDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const zero = y.getPixelForValue(0);
      ctx.save();
      ctx.lineWidth = 1.2;
      ctx.lineJoin = 'round';
      spikes.forEach((s) => {
        const [a, b] = [x.getPixelForValue(s.from), x.getPixelForValue(s.to)];
        [[s.better, BETTER], [-s.worse, WORSE]].filter(([n]) => n).forEach(([n, look]) => {
          ctx.beginPath();
          ctx.moveTo(a, zero);
          ctx.lineTo((a + b) / 2, y.getPixelForValue(n));
          ctx.lineTo(b, zero);
          ctx.closePath();
          ctx.fillStyle = look.fill;
          ctx.fill();
          ctx.strokeStyle = look.edge;
          ctx.stroke();
        });
      });
      ctx.restore();
    },
  };
}

// The number of counties beside the tips of the tallest spikes, and what up and down mean at the left. A number stands
// on the side of its tip where it cannot be taken for another spike's, or is left out (the tooltip has it).
function spikeWords(spikes, phone) {
  const tallest = (side) => spikes.filter((s) => s[side] >= PEAK_LEAST)
    .sort((a, b) => b[side] - a[side]).slice(0, phone ? PEAKS.phone : PEAKS.page);
  const sides = [['better', BETTER, 1], ['worse', WORSE, -1]].map(([side, look, sign]) => (
    { side, look, sign, peaks: tallest(side) }));
  return {
    id: 'changeWords',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { left, right }, scales: { x, y } } = c;
      ctx.save();
      sides.forEach(({ side, look, sign, peaks }) => {
        const tips = spikes.filter((s) => s[side]).map((s) => (
          { s, x: x.getPixelForValue((s.from + s.to) / 2), y: y.getPixelForValue(sign * s[side]) }));
        ctx.fillStyle = look.text;
        ctx.font = `600 11px ${FONT_FAMILY}`;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.9)';
        ctx.lineWidth = 3;
        const placed = [];                                               // the tallest first, and none on another
        peaks.forEach((s) => {
          const tip = tips.find((t) => t.s === s);
          const level = tip.y + 4 * sign;                                // beside the tip, so spikes get the height
          const free = ({ at, width }) => at >= left && at + width <= right
            && !placed.some((p) => at < p.at + p.width + 4 && at + width + 4 > p.at)
            && !tips.some((t) => t !== tip && t.x > at - 2 && t.x < at + width + 2 && Math.abs(t.y - level) < CLEAR);
          const number = String(s[side]);
          const spot = (placed.length ? [number] : [countiesOf(s[side]), number])   // the first says what is counted
            .map((words) => ({ words, width: ctx.measureText(words).width }))
            .flatMap(({ words, width }) => [{ words, width, at: tip.x + 5 }, { words, width, at: tip.x - 5 - width }])
            .find(free);
          if (spot) {
            placed.push(spot);
            ctx.strokeText(spot.words, spot.at, level);
            ctx.fillText(spot.words, spot.at, level);
          }
        });
        ctx.font = `600 ${phone ? 11 : 12}px ${FONT_FAMILY}`;
        ctx.textAlign = 'right';
        ctx.fillText(look.name, left - 8, (y.getPixelForValue(0) + y.getPixelForValue(sign > 0 ? y.max : y.min)) / 2);
      });
      ctx.restore();
    },
  };
}

function stateChart(place, weekly, start) {
  const { weeks } = weekly;
  const spikes = weeks.slice(1).map((week, i) => ({
    ...compare(weekly, i, i + 1), from: dayNumber(weeks[i]), to: dayNumber(week), before: weeks[i], week,
  }));
  const latest = weeks.length - 1;
  const most = (side) => spikes.reduce((a, b) => (b[side] > a[side] ? b : a));
  const [best, worst] = [most('better'), most('worse')];
  const now = compare(weekly, start, latest);
  const high = Math.max(best.better, PEAK_LEAST);
  const low = Math.max(worst.worse, PEAK_LEAST);
  const [from, to] = datedPair(weeks, weeks[0], weeks[latest]);
  const on = (iso) => dated(weeks, iso);
  const room = ((high + low) * TIP) / Math.max(40, place.height - UNDER - 2 * TIP);   // for the numbers at the tips
  return {
    title: stateTitle(weekly, spikes),
    note: `Counties that changed category, by week.${CAN_POINT && !place.print ? ' Click a week to start there.' : ''}`,
    key: comparedKey(weeks, start),
    summary: `Counties that moved to a better or a worse Drought Monitor category each week, ${from} to ${to}. `
      + `Most better: ${best.better}, in the week to ${on(best.week)}. Most worse: ${worst.worse}, in the week to ${on(worst.week)}. `
      + `Since ${on(weeks[start])}: ${now.better} better, ${now.worse} worse.`,
    table: { columns: ['week_to', 'counties_better', 'counties_worse'], rows: spikes.map((s) => [s.week, s.better, s.worse]) },
    config: chartConfig({
      datasets: [{   // the spikes are drawn by drawSpikes; these bars are what the pointer finds
        data: spikes.map((s) => ({ ...s, x: (s.from + s.to) / 2, y: s.better || -s.worse })),
        backgroundColor: 'transparent',
      }],
      x: timeScale(spikes[0].from, spikes[spikes.length - 1].to),
      y: {
        min: -low - room,
        max: high + room,
        afterFit: (scale) => { scale.width = NAMES.state; },
        afterBuildTicks: (scale) => { scale.ticks = [{ value: 0 }]; },
        ticks: { display: false },
        grid: { color: INK2 },
        border: { display: false },
      },
      padding: { top: 4 },
      tooltip: {
        callbacks: {
          title: ([item]) => (item ? datedPair(weeks, item.raw.before, item.raw.week).join(' to ') : ''),
          label: ({ raw }) => (raw.better || raw.worse
            ? [`Better: ${countiesOf(raw.better)}`, `Worse: ${countiesOf(raw.worse)}`] : ['No county changed category']),
          footer: ([item]) => (item && CAN_POINT ? `Click to compare the map from ${on(item.raw.before)}` : ''),
        },
      },
      options: { onClick: (event, [found]) => { if (found && CAN_POINT) pickWeek(spikes[found.index].before); } },
      plugins: [
        comparedTime(spikes[start].from, spikes[spikes.length - 1].to), drawSpikes(spikes), spikeWords(spikes, place.phone),
      ],
    }),
  };
}

// ------------------------------------------------------------------ a county: the staircase
const wordOf = (weekly, category) => (category < 0 ? 'no drought' : weekly.words[category].toLowerCase());

// "Howell County got better by Dec 8, from exceptional to extreme drought" (the change came between two maps, and the
// staircase draws it at the start of the week up to the later one).
function countyTitle(name, weekly, values) {
  const { weeks } = weekly;
  const known = values.map((category, i) => i).filter((i) => values[i] !== null);
  if (values[weeks.length - 1] === null) {
    return `${name}'s category for ${dated(weeks, weeks[weeks.length - 1])} is not available yet`;
  }
  let k = known.length - 1;
  while (k > 0 && values[known[k]] === values[known[k - 1]]) {
    k -= 1;
  }
  const now = values[weeks.length - 1];
  if (!k) {
    const time = known.length === weeks.length ? '12 months' : `${known.length} weeks with data`;
    return now < 0 ? `${name} had no drought in the last ${time}` : `${name} has not changed in the last ${time}: ${wordOf(weekly, now)}`;
  }
  const [before, i] = [known[k - 1], known[k]];
  const from = wordOf(weekly, values[before]);
  const both = values[before] > 0 && now > 0;    // "from severe to extreme drought"
  return `${name} got ${now < values[before] ? 'better' : 'worse'} by ${dated(weeks, weeks[i])}, from `
    + `${both ? from.replace(' drought', '') : from} to ${wordOf(weekly, now)}`;
}

// The weeks as spells in one category: { category, from, to (day numbers), first, last (weeks), weeks (how many) }. A
// week is the seven days up to its map, as in the statewide chart; a week with no value is in no spell.
function spellsOf(weekly, values) {
  const spells = [];
  values.forEach((category, i) => {
    const week = weekly.weeks[i];
    const [from, to] = [dayNumber(week) - 7, dayNumber(week)];
    const now = spells[spells.length - 1];
    if (now && now.category === category && now.to === from) {
      Object.assign(now, { to, last: week, weeks: now.weeks + 1 });
    } else if (category !== null) {
      spells.push({ category, from, to, first: week, last: week, weeks: 1 });
    }
  });
  return spells;
}

// The stairs in the Drought Monitor's colors, each with its category written in it where there is room (beside the
// line of the start week, when that crosses it).
function drawStairs(spells, colors, startDay) {
  return {
    id: 'changeStairs',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { bottom }, scales: { x, y } } = c;
      const px = (day) => x.getPixelForValue(day);
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      spells.forEach((s) => {
        const none = s.category < 0;
        const top = y.getPixelForValue(s.category + 1);
        const [a, b, line] = [s.from, s.to, startDay].map(px);
        if (!none) {
          ctx.fillStyle = colors[s.category];
          ctx.fillRect(a, top, b - a, bottom - top);
        }
        const words = none ? 'No drought' : `D${s.category}`;
        const [from, to] = line <= a || line >= b ? [a, b] : line - a > b - line ? [a, line] : [line, b];
        if (ctx.measureText(words).width + 8 <= to - from && (none || bottom - top > 13)) {
          ctx.fillStyle = none ? INK : textOn(colors[s.category]);
          ctx.fillText(words, (from + to) / 2, none ? bottom - 9 : (top + bottom) / 2);
        }
      });
      ctx.restore();
    },
  };
}

function countyChart(place, weekly, start) {
  const { weeks } = weekly;
  const values = weeks.map((week, i) => categoryAt(weekly, place.fips, i));
  const spells = spellsOf(weekly, values);
  const latest = weeks.length - 1;
  const days = weeks.map(dayNumber);
  // The line along the stairs: three points a week, at its start, middle and end (just inside, so the pointer finds the
  // week it is in), and a point with no value after a spell that ends in weeks without data, so the line breaks there.
  const points = spells.flatMap((spell, k) => [
    ...days.flatMap((day, i) => (day > spell.from && day <= spell.to
      ? [day - 6.99, day - 3.5, day - 0.01].map((x) => ({ x, y: spell.category + 1, i, spell })) : [])),
    ...(spells[k + 1] && spells[k + 1].from > spell.to ? [{ x: spell.to, y: null }] : []),
  ]);
  const named = (category) => (category === null ? 'Not available' : category < 0 ? 'No drought' : `D${category} ${weekly.words[category]}`);
  const codeOf = (category) => (category < 0 ? 'None' : `D${category}`);
  const highest = Math.max(...spells.map((s) => s.category));
  const [from, to] = datedPair(weeks, weeks[0], weeks[latest]);
  const on = (iso) => dated(weeks, iso);
  return {
    title: countyTitle(place.name, weekly, values),
    note: CAN_POINT && !place.print ? 'Click a week to start the map there.' : '',
    key: comparedKey(weeks, start),
    summary: `The worst Drought Monitor category covering 10% or more of ${place.name}, week by week, ${from} to ${to}. `
      + `Highest: ${named(highest)}. On ${on(weeks[start])}: ${named(values[start])}. Latest: ${named(values[latest])}.`,
    table: { columns: ['week', 'category'], rows: weeks.map((week, i) => [week, named(values[i])]) },
    config: chartConfig({
      type: 'line',
      datasets: [{
        data: points,
        borderColor: NAVY,
        borderWidth: 1.8,
        pointRadius: 0,
        pointHoverRadius: 4,
        pointHoverBackgroundColor: NAVY,
      }],
      x: timeScale(days[0] - 7, days[latest]),
      y: {
        min: 0,
        max: 5.15,
        afterFit: (scale) => { scale.width = place.phone ? NAMES.countyPhone : NAMES.county; },
        afterBuildTicks: (scale) => { scale.ticks = [0, 1, 2, 3, 4, 5].map((value) => ({ value })); },
        ticks: {
          font: { family: FONT_FAMILY, size: place.height < SHORT ? 10 : 11 },
          callback: (value) => (place.phone ? codeOf(value - 1) : named(value - 1)),
        },
        grid: { color: GRID },
      },
      tooltip: {
        callbacks: {
          title: ([item]) => (item ? `Week to ${on(weeks[item.raw.i])}` : ''),
          label: ({ raw: { i, spell } }) => [named(values[i]), spell.weeks === 1 ? 'For this week only'
            : `${spell.weeks} weeks in a row, ${datedPair(weeks, spell.first, spell.last).join(' to ')}`],
          footer: ([item]) => (item && CAN_POINT && item.raw.i < latest ? `Click to compare the map from ${on(weeks[item.raw.i])}` : ''),
        },
      },
      options: { onClick: (event, [found]) => { if (found && CAN_POINT) pickWeek(weeks[points[found.index].i]); } },
      plugins: [
        comparedTime(days[start], days[latest]), drawStairs(spells, weekly.colors, days[start]),
      ],
    }),
  };
}

export function build(place, [file]) {
  const weekly = file && knownWeeks(file);
  const known = weekly && (place.statewide || (weekly.county_worst[place.fips] || []).some(Number.isInteger));
  if (!known || weekly.weeks.length < 2) {
    return { title: `${place.name}: better or worse`, empty: 'No weekly Drought Monitor history for this place yet.' };
  }
  const start = startIndexOf(weekly.weeks, extraParam(START_PARAM));
  return place.statewide ? stateChart(place, weekly, start) : countyChart(place, weekly, start);
}
