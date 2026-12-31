// The four outlooks of the Climate Prediction Center (c610p, c814p: precipitation; c610t, c814t: temperature): which days
// is this about, which way does it lean, and how sure is it? One drawing in two parts that share one scale of chance.
// Left, the next two weeks as a calendar: the view's outlook is a solid block over its days, standing on the line of
// even odds (33%) and as tall as its chance, up for wetter or warmer and down for drier or colder. The other outlook of
// the same kind is a quiet dashed block. Right (not on a phone), every county as a dot at the height of its own chance.
// Values: dock/outlook.json (pipeline/features/g_outlook.py). CPC gives the leading outcome and its chance only, so the
// chances of the other outcomes are not shown.
import {
  DAY_MS, chartConfig, dayNumber, isoOf, shortDay, plural, INK, INK2, NAVY, FONT_FAMILY,
} from './tools.js';

export const files = ['dock/outlook.json'];

const EVEN = 33;             // percent: past years are sorted into three equal groups, so 33% leans no way
const DAYS = 14;
const PAIR = { c610p: 'c814p', c814p: 'c610p', c610t: 'c814t', c814t: 'c610t' };
const WAYS = { p: { 1: 'wetter', '-1': 'drier' }, t: { 1: 'warmer', '-1': 'colder' } };
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
const SLAB = 2.2;            // half the thickness (in percent) of the block of a "near normal" outlook
const CALENDAR_SHARE = 0.62; // of the width; the counties' dots get the rest
const GAP = 22;              // px between the two parts
const SCALE_WIDTH = 75;      // px, about what the scale's words and the padding take of the width
const LOW = 110;             // px: a dock lower than this (a short laptop window) gets one-line labels and smaller dots

const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const weekday = (day) => WEEKDAYS[new Date(day * DAY_MS).getUTCDay()];

// "Jan 5-9", or "Dec 30-Jan 3" across months.
function daysText(period) {
  const [a, b] = [shortDay(period.start), shortDay(period.end)];
  return a.split(' ')[0] === b.split(' ')[0] ? `${a}-${b.split(' ')[1]}` : `${a}-${b}`;
}

const withChance = (step) => (step.chance ? `${step.words} (${step.chance})` : step.words);

// Where a step ends on the scale: up from even odds for wetter or warmer, down for drier or colder.
const heightOf = (step) => EVEN + step.side * (step.hi - EVEN);

// ------------------------------------------------------------------ the title
// "leans wetter", "is likely warmer", "leans near normal", "could go either way".
function verb(step) {
  if (step.side) {
    return step.words.startsWith('Likely') ? `is ${lower(step.words)}` : lower(step.words);
  }
  return step.lo === null ? 'could go either way' : 'leans near normal';
}

// "Missouri is likely warmer for Jan 5-9, with lower odds for Jan 7-13".
function titleOf(who, own, other, ways) {
  const start = `${who} ${verb(own.step)} for ${own.days}`;
  if (!other) {
    return start;
  }
  if (own.step.side !== other.step.side || (own.step.lo === null) !== (other.step.lo === null)) {
    const turn = other.step.side ? ways[other.step.side] : other.step.lo === null ? 'at even odds' : 'near normal';
    return `${start} but ${turn} for ${other.days}`;
  }
  if (own.step.lo === other.step.lo || own.step.side === 0) {
    return `${start} and for ${other.days}`;
  }
  const more = other.step.lo > own.step.lo ? 'higher' : 'lower';
  return `${start}, with ${more} odds for ${other.days}`;
}

// Statewide the title speaks for the counties: "Missouri" when all of them lean the same way, "Most of Missouri" when
// more than half do, else how many lean each way.
function stateTitle(file, view, own, other, ways) {
  const sides = Object.values(file.counties).map((c) => file.steps[view][c[view]].side);
  const same = sides.filter((side) => side === own.step.side).length;
  if (same * 2 > sides.length) {
    return titleOf(same === sides.length ? 'Missouri' : 'Most of Missouri', own, other, ways);
  }
  const count = (side) => sides.filter((s) => s === side).length;
  const parts = [[1, ways[1]], [0, 'near normal'], [-1, ways[-1]]].filter(([side]) => count(side))
    .map(([side, word]) => `${count(side)} lean ${word}`);
  return `Missouri is split for ${own.days}: of ${sides.length} counties, ${parts.join(', ')}`;
}

// ------------------------------------------------------------------ the drawing
const fontOf = (size, bold = false) => `${bold ? '600 ' : ''}${size}px ${FONT_FAMILY}`;

// Words with a white halo, so a line of the grid behind them never runs through the letters. Returns their width.
function words(ctx, text, x, y, font, color = INK, halo = true) {
  ctx.font = font;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  if (halo) {
    ctx.strokeStyle = '#FFFFFF';
    ctx.lineWidth = 4;
    ctx.lineJoin = 'round';
    ctx.strokeText(text, x, y);
  }
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
  return ctx.measureText(text).width;
}

// The outlook blocks: the quiet one first, then the view's own, each with its words. low: the dock is low (a laptop's
// short window), so every label is one line. normalLines: what normal is, written in the days before the outlooks.
// scaleWords: what the height above and below the line of even odds means ('' where nothing is drawn).
function blocksPlugin({ own, other, normalLines, scaleWords, phone, low }) {
  const size = phone ? 11 : 12.5;
  const line = size + 3.5;
  const box = (c, item) => {
    const { x, y } = c.scales;
    const { step } = item;
    const [a, b] = (step.side ? [EVEN, heightOf(step)] : [EVEN - SLAB, EVEN + SLAB]).map((v) => y.getPixelForValue(v));
    return {
      x0: Math.round(x.getPixelForValue(item.first)) + 1,
      x1: Math.round(x.getPixelForValue(item.last + 1)) - 1,
      y0: Math.round(Math.min(a, b)),
      y1: Math.round(Math.max(a, b)),
    };
  };
  // One or two lines of words: in the middle of a block tall enough for them, else just above it (below it, when the
  // block hangs down). text: [bold, plain]. plate: a white ground for words on a strong color, which neither dark nor
  // white letters stand out from enough (WCAG AA).
  const label = (c, { y0, y1 }, side, x, text, { color, plate = false }) => {
    const { ctx } = c;
    const lines = low || !text[1] ? 1 : 2;
    const tall = lines * line;
    const inside = y1 - y0 >= tall + 2;
    const { top, bottom } = c.chartArea;
    const middle = inside ? (y0 + y1) / 2 : side < 0 ? y1 + tall / 2 + 2 : y0 - tall / 2 - 2;
    const first = Math.min(Math.max(middle, top - 6 + tall / 2), bottom - tall / 2) - ((lines - 1) * line) / 2;
    const [boldFont, plainFont] = [fontOf(size, true), fontOf(size - 0.5)];
    ctx.font = boldFont;
    const wide = ctx.measureText(text[0]).width;
    if (inside && plate) {
      ctx.font = plainFont;
      const plain = ctx.measureText(text[1]).width;
      ctx.fillStyle = 'rgba(255, 255, 255, 0.94)';
      ctx.beginPath();
      ctx.roundRect(x - 5, first - line / 2 - 1, (low ? wide + 6 + plain : Math.max(wide, plain)) + 10, tall + 2, 3);
      ctx.fill();
    }
    words(ctx, text[0], x, first, boldFont, color, !inside);
    words(ctx, text[1], low ? x + wide + 6 : x, low ? first : first + line, plainFont, color, !inside);
  };
  return {
    id: 'outlookBlocks',
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const { left, top, bottom } = c.chartArea;
      ctx.save();
      [other, own].filter(Boolean).forEach((item) => {
        const { x0, x1, y0, y1 } = box(c, item);
        const isOwn = item === own;
        ctx.globalAlpha = isOwn ? 1 : 0.3;
        ctx.fillStyle = item.color;
        ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = isOwn ? INK : INK2;
        ctx.lineWidth = isOwn ? 1.3 : 1;
        ctx.setLineDash(isOwn ? [] : [4, 3]);
        ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      });
      ctx.setLineDash([]);
      const mine = box(c, own);
      const chance = phone || low ? own.step.chance.replace(/ of .*/, '') : own.step.chance;
      // A flat block's words stand over the days the quiet block does not reach, when that block ends first.
      const flat = mine.y1 - mine.y0 < line + 2 && !phone && other && other.last < own.last;
      label(c, mine, own.step.side, (flat ? c.scales.x.getPixelForValue(other.last + 1) : mine.x0) + 7,
        [own.step.words, chance], { color: INK, plate: true });
      if (other && !phone) {
        const theirs = box(c, other);
        const x = (other.last > own.last ? mine.x1 : theirs.x0) + 7;   // the days the two do not share
        label(c, theirs, other.step.side, x, low ? [lower(other.step.words), ''] : [other.days, lower(other.step.words)],
          { color: other.step.side && theirs.y1 - theirs.y0 > line ? INK : INK2 });
      }
      // What normal is, in the empty days before the first outlook: above the line, or below it when only that is used.
      const until = c.scales.x.getPixelForValue(Math.min(own.first, other ? other.first : own.first));
      if (normalLines && until - left > 170) {
        const even = c.scales.y.getPixelForValue(EVEN);
        const y = !scaleWords.up && scaleWords.down ? even + line / 2 + 4 : even - (low ? line : 2 * line) + 3;
        const wide = words(ctx, normalLines[0], left + 10, y, fontOf(size - 0.5), INK2);
        words(ctx, normalLines[1], left + 10 + (low ? wide + 5 : 0), low ? y : y + line, fontOf(size - 0.5, true), INK2);
      }
      if (!(low && scaleWords.up && scaleWords.down)) {     // no room for them beside the rest
        words(ctx, scaleWords.up, left + 10, top + 6, fontOf(11), INK2);
        words(ctx, scaleWords.down, left + 10, bottom - 7, fontOf(11), INK2);
      }
      ctx.restore();
    },
  };
}

// The line of even odds under the blocks, the gap between the two parts, and how many counties each row of dots is.
function linesPlugin(laid, split) {
  return {
    id: 'outlookLines',
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const { left, right, top, bottom } = c.chartArea;
      const at = Math.round(c.scales.y.getPixelForValue(EVEN)) + 0.5;
      ctx.save();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(left, at);
      ctx.lineTo(right, at);
      ctx.stroke();
      if (split) {
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(c.scales.x.right + 1, top - 4, GAP - 4, bottom - top + 8);
      }
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      c.ctx.save();
      let above = -Infinity;       // rows run from the top down; words closer than a line of text move apart
      (split ? laid.rows : []).forEach((row) => {
        above = Math.max(c.scales.y.getPixelForValue(row.at), above + 12);
        words(c.ctx, row.text, c.scales.counties.getPixelForValue(row.end) + 10, above, fontOf(11.5, row.bold));
      });
      c.ctx.restore();
    },
  };
}

// Every county as a dot at the height of its chance, in two lines of dots per step. Near even odds there is no room for
// all the rows at their exact heights: the near-normal counties stand just under the line when others stand just above
// it (or over it, when others hang below), and rows that would touch are moved outward. Worked out again whenever the
// chart gets a new size. width, height: of the chart, px; percents: how much of the scale is drawn. x runs from 0 to 1.
function countyDots(file, view, place, { width, height, percents, radius }) {
  const px = (width - SCALE_WIDTH) * (1 - CALENDAR_SHARE);
  const perPercent = (height - 38) / percents;       // 38 px: the days under the plot, and the padding
  const steps = file.steps[view];
  const byStep = steps.map(() => []);
  Object.keys(file.counties).forEach((fips) => byStep[file.counties[fips][view]].push(fips));
  const has = (side) => steps.some((step) => step.side === side);
  const both = has(1) && has(-1);
  const thick = (2 * radius + 1) / perPercent;       // one line of dots, in percent of the scale
  const nearest = { 1: EVEN + (both && has(0) ? thick / 2 : 0), '-1': EVEN - (both && has(0) ? thick / 2 : 0) };
  const heights = new Map();                         // step -> where the middle of its row is
  steps.forEach((step) => {
    if (!step.side) {
      heights.set(step, both || (!has(1) && !has(-1)) ? EVEN : has(1) ? EVEN - thick - 1 : EVEN + thick + 1);
    }
  });
  [...steps].filter((step) => step.side).sort((a, b) => a.lo - b.lo).forEach((step) => {
    const exact = EVEN + step.side * ((step.lo + step.hi) / 2 - EVEN);
    const free = nearest[step.side] + step.side * thick;
    heights.set(step, step.side > 0 ? Math.max(exact, free) : Math.min(exact, free));
    nearest[step.side] = heights.get(step) + step.side * thick;
  });
  const dots = [];
  const rows = [];
  byStep.forEach((names, index) => {
    const step = steps[index];
    const lines = !step.side && both ? 1 : 2;
    const middle = heights.get(step);
    names.sort((a, b) => (b === place.fips) - (a === place.fips)
      || place.counties.get(a).county.localeCompare(place.counties.get(b).county));
    const across = Math.ceil(names.length / lines);
    const pitch = Math.min(2 * radius + 1, (px - GAP - 135) / across);
    names.forEach((fips, i) => {
      const line = lines === 2 ? 0.5 - (i % 2) : 0;
      dots.push({ x: (GAP + radius + Math.floor(i / lines) * pitch) / px, y: middle + line * thick, fips, step });
    });
    const here = names[0] === place.fips;
    rows.push({
      at: middle,
      end: (GAP + radius + (across - 1) * pitch) / px,
      bold: here,
      text: !here ? plural(names.length, 'county', 'counties')
        : place.counties.get(place.fips).county + (names.length > 1 ? ` and ${names.length - 1} more` : ''),
    });
  });
  dots.sort((a, b) => (a.fips === place.fips) - (b.fips === place.fips));   // the picked county is drawn last, on top
  rows.sort((a, b) => b.at - a.at);
  return { dots, rows };
}

// ------------------------------------------------------------------ words for screen readers, and the CSV
function summaryOf(file, view, own, other, normalLines) {
  const steps = file.steps[view];
  const counts = steps.map((step, index) => [step, Object.values(file.counties).filter((c) => c[view] === index).length]);
  const said = counts.map(([step, n]) => `${lower(withChance(step))} in ${plural(n, 'county', 'counties')}`).join('; ');
  return `A two-week calendar. ${own.days}: ${lower(withChance(own.step))}.`
    + (other ? ` ${other.days}: ${lower(withChance(other.step))}.` : '')
    + ` 33% is even odds. ${normalLines ? `${normalLines.join(' ')}. ` : ''}By county for ${own.days}: ${said}.`;
}

function tableOf(file, view, place, own, other) {
  const rain = view.endsWith('p');
  const said = (fips, key) => {
    const index = (file.counties[fips] || {})[key];
    return Number.isInteger(index) ? [file.steps[key][index].words, file.steps[key][index].chance || 'even odds'] : ['Not available', 'Not available'];
  };
  const normalOf = (fips) => {
    const value = (file.normal[fips] || {})[view];
    const known = value || ['Not available', 'Not available'];
    return rain ? known.slice(0, 1) : known;
  };
  return {
    columns: ['county', `outlook ${own.days}`, `chance ${own.days}`,
      ...(other ? [`outlook ${other.days}`, `chance ${other.days}`] : []),
      ...(rain ? [`normal precipitation ${own.days} (in)`] : ['normal high of the month (F)', 'normal low of the month (F)'])],
    rows: Object.keys(file.counties).map((fips) => [place.counties.get(fips).county_name, ...said(fips, view),
      ...(other ? said(fips, PAIR[view]) : []), ...normalOf(fips)]),
  };
}

// ------------------------------------------------------------------ the chart
export function build(place, [file]) {
  const { view } = place;
  const kind = view.slice(-1);
  const ways = WAYS[kind];
  const rain = kind === 'p';
  const item = (key) => {
    const period = file && file.periods[key];
    const index = !period ? null : place.statewide ? file.most[key] : (file.counties[place.fips] || {})[key];
    if (!Number.isInteger(index)) {
      return null;
    }
    const step = file.steps[key][index];
    return {
      step, days: daysText(period), first: dayNumber(period.start), last: dayNumber(period.end),
      color: place.meta.view_classes[key][step.cls][0],
    };
  };
  const own = item(view);
  const what = rain ? 'precipitation outlook' : 'temperature outlook';
  if (!own) {
    return { title: `${place.name}: ${what}`, empty: 'This outlook could not be downloaded today. See Sources.' };
  }
  const today = dayNumber(file.today);
  if (own.last < today) {
    return { title: `${place.name}: ${what}`, empty: `The newest outlook is for ${own.days}, which has passed. See Sources.` };
  }
  const other = item(PAIR[view]);
  const items = [own, other].filter(Boolean);
  const first = Math.min(today, own.first);
  const last = Math.max(first + DAYS, ...items.map((i) => i.last + 1));
  const days = Array.from({ length: last - first }, (_, i) => first + i);
  const classes = place.meta.view_classes[view];

  const low = !place.phone && place.height < LOW;
  // The scale reaches 80% on the side in use (100% when a chance is higher). With both sides in use it may stop at 60%.
  // A side not in use has room for words or dots.
  const highest = (side) => Math.max(0, ...items.map((i) => i.step).concat(file.steps[view])
    .filter((step) => step.side === side).map((step) => step.hi));
  const mixed = highest(1) > 0 && highest(-1) > 0;
  const reach = (side) => (highest(side) > 80 ? 100 : mixed && highest(side) <= 60 ? 60 : 80);
  const [up, down] = [highest(1) > 0, highest(-1) > 0];
  const max = up || !down ? reach(1) : EVEN + (low || place.phone ? 26 : 15);
  const min = down ? EVEN - (reach(-1) - EVEN) : EVEN - 9;

  const normal = (file.normal[place.fips] || {})[view];
  const month = MONTH_NAMES[Number(isoOf(Math.floor((own.first + own.last) / 2)).slice(5, 7)) - 1];
  const normalText = normal === undefined ? null
    : rain ? [`Normal for ${own.days}:`, `about ${normal[1]}`] : [`Normal ${month} day:`, `high ${normal[0]}°F, low ${normal[1]}°F`];

  const split = !place.phone;
  const radius = low ? 2.1 : 3;
  const layoutFor = ({ width, height }) => countyDots(file, view, place, { width, height, percents: max - min, radius });
  const laid = layoutFor(place);
  const { dots } = laid;       // the same counties in the same order at every size
  const nameOf = (fips) => place.counties.get(fips).county_name;

  const title = place.statewide ? stateTitle(file, view, own, other, ways) : titleOf(place.name, own, other, ways);
  const config = chartConfig({
    datasets: [
      { // One clear column per day: what each day of the calendar says when pointed at.
        data: days.map((d) => ({ x: d + 0.5, y: [min, max], day: d })),
        backgroundColor: 'rgba(0, 0, 0, 0)',
        hoverBackgroundColor: 'rgba(30, 58, 98, 0.07)',
        barPercentage: 1,
        categoryPercentage: 1,
      },
      ...(split ? [{
        type: 'scatter',
        xAxisID: 'counties',
        data: dots,
        backgroundColor: dots.map((dot) => classes[dot.step.cls][0]),
        borderColor: dots.map((dot) => (dot.fips === place.fips ? NAVY : 'rgba(20, 38, 61, 0.55)')),
        borderWidth: dots.map((dot) => (dot.fips === place.fips ? 2 : 0.7)),
        radius: dots.map((dot) => (dot.fips === place.fips ? radius + 1.5 : radius)),
        hoverRadius: radius + 1.5,
        clip: false,
      }] : []),
    ],
    x: {
      type: 'linear',
      min: first,
      max: last,
      offset: false,
      stack: 'parts',
      stackWeight: CALENDAR_SHARE,
      afterBuildTicks: (scale) => {
        scale.ticks = days.map((d) => ({ value: d + 0.5 }));
      },
      ticks: {
        callback: (value) => {
          const day = Math.floor(value);
          const iso = isoOf(day);
          const date = iso.endsWith('-01') ? shortDay(iso) : String(Number(iso.slice(8)));
          if (place.phone) {
            return day === today ? 'Today' : day === today + 1 ? '' : String(Number(iso.slice(8)));   // "Today" needs two days' room
          }
          return day === today ? 'Today' : `${weekday(day)} ${date}`;
        },
      },
    },
    y: {
      min,
      max,
      afterBuildTicks: (scale) => {
        scale.ticks = [...(down ? [EVEN - 37, EVEN - 17] : []), EVEN, ...(up || !down ? [50, 70] : [])]
          .filter((v) => v >= min && v <= max).map((value) => ({ value }));
      },
      ticks: { callback: (v) => (v === EVEN ? (place.phone ? '33%' : 'Even odds') : `${EVEN + Math.abs(v - EVEN)}%`) },
    },
    interaction: { mode: 'nearest', intersect: true },
    tooltip: {
      callbacks: {
        title: ([hit]) => (hit.datasetIndex ? nameOf(hit.raw.fips) : `${weekday(hit.raw.day)}, ${shortDay(isoOf(hit.raw.day))}`),
        label: (hit) => {
          if (hit.datasetIndex) {
            return [`${withChance(hit.raw.step)}`, `for ${own.days}`];
          }
          const found = items.filter((i) => hit.raw.day >= i.first && hit.raw.day <= i.last);
          if (!found.length) {
            return hit.raw.day > own.last ? ['After the outlooks end']
              : ['Before the outlooks begin', ...(rain ? ['See Rain, Next 7 days forecast'] : [])];
          }
          return found.map((i) => `${i.days}: ${lower(withChance(i.step))}`);
        },
      },
    },
    plugins: [
      {
        id: 'outlookLayout',
        beforeUpdate(c) {
          if (split) {
            Object.assign(laid, layoutFor(c));
            c.data.datasets[1].data = laid.dots;
          }
        },
      },
      linesPlugin(laid, split),
      blocksPlugin({
        own,
        other,
        phone: place.phone,
        low: low || (place.phone && mixed),
        normalLines: normalText,
        scaleWords: {
          up: up && !place.phone ? `Chance it is ${ways[1]} than normal` : '',
          down: down && !place.phone ? `Chance it is ${ways[-1]} than normal` : '',
        },
      }),
    ],
  });
  if (split) {
    config.options.scales.counties = {
      type: 'linear', position: 'bottom', stack: 'parts', stackWeight: 1 - CALENDAR_SHARE, min: 0, max: 1, offset: false,
      grid: { display: false, drawTicks: false }, border: { display: false }, ticks: { display: false },
    };
  }
  return {
    title: place.phone ? title.replace(/(\d)-(\d)/g, '$1\u2060-\u2060$2').replace(/([A-Z][a-z][a-z]) (\d)/g, '$1\u00A0$2') : title,   // no line break inside "Jan 5-9"
    note: 'Even odds = 33%. Each dot is a county at its own chance.',
    summary: summaryOf(file, view, own, other, normalText),
    table: tableOf(file, view, place, own, other),
    config,
    placeOf: ({ datasetIndex, index }) => (datasetIndex ? { fips: dots[index].fips } : null),
    elementsOf: ({ fips }) => (split ? dots.flatMap((dot, index) => (dot.fips === fips ? [{ datasetIndex: 1, index }] : [])) : []),
  };
}
