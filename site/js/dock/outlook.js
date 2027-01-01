// The four outlooks of the Climate Prediction Center (c610p, c814p: precipitation; c610t, c814t: temperature): which days
// is this about, which way does it lean, and how sure is it? One drawing in two parts.
// Left, the next two weeks as a calendar: the view's outlook is a block over its days, standing on the line of equal
// chances (33%), up for wetter or warmer and down for drier or colder. CPC gives the chance as a range ("70-80%"): the
// block is solid up to the low end and light from there to the high end. The other outlook of the same kind is a quiet dashed
// block. Right (not on a phone), every county as a dot, one row per chance: near normal on the line, the others above or
// below it, each row with its chance in words.
// Values: dock/outlook.json (pipeline/features/g_outlook.py). CPC gives the leading outcome and its chance only, so the
// chances of the other outcomes are not shown.
import {
  DAY_MS, chartConfig, dayNumber, isoOf, shortDay, plural, INK, INK2, NAVY, FONT_FAMILY, AXIS_FONT,
} from './tools.js';

export const files = ['dock/outlook.json'];

const EVEN = 33;             // percent: past years are sorted into three equal groups, so 33% leans no way
const DAYS = 14;
const PAIR = { c610p: 'c814p', c814p: 'c610p', c610t: 'c814t', c814t: 'c610t' };
const WAYS = { p: { 1: 'wetter', '-1': 'drier' }, t: { 1: 'warmer', '-1': 'colder' } };
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
const EVEN_WORDS = 'Equal chances';
const SLAB = 2.2;            // half the thickness (in percent) of the block of a "near normal" outlook
const CALENDAR_SHARE = 0.56; // of the width; the counties' dots get the rest
const GAP = 22;              // px between the two parts
const ROW_WORDS = 11.5;      // px, the words beside a row of dots
const LABEL = 12;            // px, the height those words need
const LOW = 110;             // px: a dock lower than this (a short laptop window) gets one-line labels and smaller dots

const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const weekday = (day) => WEEKDAYS[new Date(day * DAY_MS).getUTCDay()];

// The first and last day of an outlook in words: "Jan 5-9", or "Dec 30-Jan 3" across months.
export function daysText({ start, end }) {
  const [a, b] = [shortDay(start), shortDay(end)];
  return a.split(' ')[0] === b.split(' ')[0] ? `${a}-${b.split(' ')[1]}` : `${a}-${b}`;
}

// Keeps "Jan 5-9" and "Jun 30-Jul 6" on one line of a phone's two-line title.
export function keepDates(title) {
  return title.replace(/(\d)-(\d|[A-Z])/g, '$1\u2060-\u2060$2').replace(/([A-Z][a-z][a-z]) (\d)/g, '$1\u00A0$2');
}

// Today in Missouri, as a day number: by the reader's clock, or the day the data were built when that is later. (The data
// are built in the morning; the page is also read after midnight, and on a day the build fails.)
export function todayInMissouri(file) {
  const here = new Date().toLocaleDateString('en-CA', { timeZone: 'America/Chicago' });   // "2027-01-05"
  return Math.max(dayNumber(here), dayNumber(file.today));
}

// "Leans wetter (33-40% chance of above normal)", "36% chance of near normal", "Equal chances".
const withChance = (step) => (step.side ? `${step.words} (${step.chance})` : step.chance || step.words);

// A chance on the scale: up from equal chances for wetter or warmer, down for drier or colder.
const heightOf = (side, chance) => EVEN + side * (chance - EVEN);

// The kinds of outlook a title counts: 1, -1, 'normal' or 'even' (equal chances, which is not a lean to near normal).
const kindOf = (step) => step.side || (step.lo === null ? 'even' : 'normal');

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
  if (kindOf(own.step) !== kindOf(other.step)) {
    const turn = other.step.side ? ways[other.step.side] : other.step.lo === null ? 'could go either way' : 'near normal';
    return `${start} but ${turn} for ${other.days}`;
  }
  if (own.step.lo === other.step.lo || own.step.side === 0) {
    return `${start} and for ${other.days}`;
  }
  const more = other.step.lo > own.step.lo ? 'higher' : 'lower';
  return `${start}, with ${more} odds for ${other.days}`;
}

// The kinds of outlook of all counties, and whether no kind holds in more than half of them.
const kindsOf = (file, view) => Object.values(file.counties).map((c) => kindOf(file.steps[view][c[view]]));
function isSplit(file, view) {
  const kinds = kindsOf(file, view);
  return !kinds.some((kind) => kinds.filter((k) => k === kind).length * 2 > kinds.length);
}

// Statewide the title speaks for the counties: "Missouri" when all of them have the same kind of outlook, "Most of
// Missouri" when more than half do, else how many lean each way.
function stateTitle(file, view, own, other, ways) {
  const kinds = kindsOf(file, view);
  const count = (...of) => kinds.filter((kind) => of.includes(kind)).length;
  if (!isSplit(file, view)) {
    const who = count(kindOf(own.step)) === kinds.length ? 'Missouri' : 'Most of Missouri';
    return other && isSplit(file, PAIR[view]) ? `${titleOf(who, own, null, ways)} but is split for ${other.days}`
      : titleOf(who, own, other, ways);
  }
  const flat = !count('even') ? 'near normal' : !count('normal') ? 'equal chances' : 'with no lean';
  const parts = [[count(1), ways[1]], [count(-1), ways[-1]], [count('normal', 'even'), flat]].filter(([n]) => n);
  return `Missouri is split for ${own.days}: ${parts.map(([n, word], i) => `${n} ${i ? '' : 'counties '}${word}`).join(', ')}`;
}

// ------------------------------------------------------------------ the drawing
const fontOf = (size, bold = false) => `${bold ? '600 ' : ''}${size}px ${FONT_FAMILY}`;
const ruler = document.createElement('canvas').getContext('2d');

function widthOf(text, font) {
  ruler.font = font;
  return ruler.measureText(text).width;
}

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
// scaleWords: what the height above and below the line of equal chances means ('' where nothing is drawn), and brief, the same
// in fewer words. own.common: the
// state is split, and its block is the most common outlook, not that of most counties.
function blocksPlugin({ own, other, normalLines, scaleWords, phone, low }) {
  const size = phone ? 11 : 12.5;
  const line = size + 3.5;
  const box = (c, item) => {
    const { x, y } = c.scales;
    const { step } = item;
    const [a, b] = (step.side ? [EVEN, heightOf(step.side, step.hi)] : [EVEN - SLAB, EVEN + SLAB]).map((v) => y.getPixelForValue(v));
    return {
      x0: Math.round(x.getPixelForValue(item.first)) + 1,
      x1: Math.round(x.getPixelForValue(item.last + 1)) - 1,
      y0: Math.round(Math.min(a, b)),
      y1: Math.round(Math.max(a, b)),
      low: step.side ? Math.round(y.getPixelForValue(heightOf(step.side, step.lo))) : null,   // the low end of the range
    };
  };
  // One or two lines of words ([bold, plain]) of a block, placed: where "inside", in the middle of it, "above" or "below" it.
  // Without where: inside when the block is tall enough, else just above it. For a block that hangs down, just below it, or
  // above the line when there is no room below and nothing stands there (clear).
  const linesOf = (text) => (low || !text[1] ? 1 : 2);
  const holds = ({ y0, y1 }, text) => y1 - y0 >= linesOf(text) * line + 2;
  const placed = (c, block, side, at, text, { clear = false, where = null }) => {
    const { y0, y1 } = block;
    const lines = linesOf(text);
    const tall = lines * line;
    const { top, bottom } = c.chartArea;
    const below = side < 0 && !(clear && y1 + tall + 2 > bottom);
    const spot = where || (holds(block, text) ? 'inside' : below ? 'below' : 'above');
    const middle = { inside: (y0 + y1) / 2, below: y1 + tall / 2 + 2, above: y0 - tall / 2 - 2 }[spot];
    const held = Math.min(Math.max(middle, top - 6 + tall / 2), bottom - tall / 2);      // kept inside the plot
    const first = held - ((lines - 1) * line) / 2;
    const wide = widthOf(text[0], fontOf(size, true));
    const plain = widthOf(text[1], fontOf(size - 0.5));
    const whole = low && plain ? wide + 6 + plain : Math.max(wide, plain);
    const x = Math.min(at, c.scales.x.right - whole - 2);
    const fits = Math.abs(held - middle) <= 4 && (spot !== 'inside' || holds(block, text));     // really stands there
    return { text, inside: spot === 'inside', fits, x, first, wide, x0: x, x1: x + whole, y0: first - line / 2, y1: first - line / 2 + tall };
  };
  let taken = [];        // the blocks and the words drawn so far, { x0, y0, y1 }: the scale's words keep clear of them
  // plate: a white ground for words on a strong color, which neither dark nor white letters stand out from enough (WCAG AA).
  const draw = (c, spot, color, plate = false) => {
    const { ctx } = c;
    const { text, inside, x, first, wide, x1, y0, y1 } = spot;
    taken.push(spot);
    if (inside && plate) {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.94)';
      ctx.beginPath();
      ctx.roundRect(x - 5, y0 - 1, x1 - x + 10, y1 - y0 + 2, 3);
      ctx.fill();
    }
    words(ctx, text[0], x, first, fontOf(size, true), color, !inside);
    words(ctx, text[1], low ? x + wide + 6 : x, low ? first : first + line, fontOf(size - 0.5), color, !inside);
  };
  return {
    id: 'outlookBlocks',
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const { left, top, bottom } = c.chartArea;
      taken = [own, other].filter(Boolean).map((item) => box(c, item));
      ctx.save();
      [other, own].filter(Boolean).forEach((item) => {
        const { x0, x1, y0, y1, low: end } = box(c, item);
        const isOwn = item === own;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
        ctx.fillStyle = item.color;
        ctx.globalAlpha = isOwn ? 0.45 : 0.15;                      // the whole range, light
        ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
        ctx.globalAlpha = isOwn ? 1 : 0.3;                          // up to its low end, solid
        const [from, to] = end === null ? [y0, y1] : item.step.side > 0 ? [end, y1] : [y0, end];
        ctx.fillRect(x0, from, x1 - x0, to - from);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = isOwn ? INK : INK2;
        ctx.lineWidth = isOwn ? 1.3 : 1;
        ctx.setLineDash(isOwn ? [] : [4, 3]);
        ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      });
      ctx.setLineDash([]);
      const mine = box(c, own);
      const { step } = own;
      const later = other && other.last < own.last;
      const range = `${step.lo}-${step.hi}%`;
      // "36% chance" has to do where the whole words would run into those of the quiet block (a tablet, the printed page).
      const chance = widthOf(step.chance, fontOf(size - 0.5));
      const tight = other && (later
        ? !step.side && c.scales.x.right - chance - 10 < box(c, other).x0 + 7 + widthOf(other.step.words, fontOf(size - 0.5))
        : chance + 12 > mine.x1 - mine.x0);
      let said = !step.side && step.chance && (phone || low) ? [`${step.words}, ${step.lo}%`, '']
        : [own.common ? 'Most common' : step.words, step.side && low ? range : phone || tight ? step.chance.replace(/ of .*/, '') : step.chance];
      if (phone && low && step.side && other) {            // one line on a phone: the range alone when there is no room for more
        const room = later && !holds(mine, said) ? c.scales.x.right - c.scales.x.getPixelForValue(other.last + 1) : mine.x1 - mine.x0;
        said = widthOf(said[0], fontOf(size, true)) + widthOf(range, fontOf(size - 0.5)) + 15 > room ? [range, ''] : said;
      }
      // Words above a low block stand over the days the quiet block does not reach, when that block ends first.
      const free = later && !holds(mine, said) ? c.scales.x.getPixelForValue(other.last + 1) : mine.x0;
      const ownWords = placed(c, mine, step.side, free + 7, said, { clear: later || !other || other.step.side <= 0 });
      draw(c, ownWords, INK, true);
      if (other) {
        const theirs = box(c, other);
        const text = phone ? [other.days, ''] : low ? [lower(other.step.words), ''] : [other.days, lower(other.step.words)];
        const color = other.step.side && theirs.y1 - theirs.y0 > line ? INK : INK2;
        const edge = phone ? 3 : 7;
        const above = { y0: theirs.y0, y1: mine.y0 };      // the part of a taller quiet block over the view's own
        const at = later ? theirs.x0 + edge : mine.x1 + edge;
        const wide = Math.max(widthOf(text[0], fontOf(size, true)), widthOf(text[1], fontOf(size - 0.5)));
        // Beside the view's own block when the words fit there, else over it; then, where the two blocks' words would run into
        // each other (on a tablet and the printed page, by their heights), the first of these places that is free, and with
        // none of them only the dates, or nothing: the title says what the other days bring.
        const places = [!later || wide + edge + 3 <= mine.x0 - theirs.x0 ? placed(c, theirs, other.step.side, at, text, { clear: true })
          : placed(c, holds(above, text) ? above : theirs, other.step.side, at, text, { where: holds(above, text) ? 'inside' : null }),
        ...[text, [text[0], '']].flatMap((lines) => ['above', 'below', 'inside'].map((where) => placed(c, theirs, other.step.side, at, lines, { where })))];
        const runsInto = (a, b) => a.x0 < b.x1 + 3 && a.x1 > b.x0 - 3 && a.y0 < b.y1 - 2 && a.y1 > b.y0 + 2;
        const spot = places.find((place, i) => !runsInto(place, ownWords) && (!i || place.fits));
        if (spot) {
          draw(c, spot, color);
        }
      }
      // What normal is, in the empty days before the first outlook: above the line, or below it when only that is used.
      const until = c.scales.x.getPixelForValue(Math.min(own.first, other ? other.first : own.first));
      if (normalLines && until - left > 170) {
        const even = c.scales.y.getPixelForValue(EVEN);
        const one = low || (scaleWords.up && even - top < 3 * line + 4);      // no room for two lines under the scale's words
        const y = !scaleWords.up && scaleWords.down ? even + line / 2 + 4 : even - (one ? line : 2 * line) + 3;
        const [plain, bold] = [fontOf(size - 0.5), fontOf(size - 0.5, true)];
        const wide = widthOf(normalLines[0], plain);
        if (!one || left + 15 + wide + widthOf(normalLines[1], bold) < until) {     // else left out: the cards say it too
          words(ctx, normalLines[0], left + 10, y, plain, INK2);
          words(ctx, normalLines[1], left + 10 + (one ? wide + 5 : 0), one ? y : y + line, bold, INK2);
        }
      }
      const wordsFont = fontOf(phone ? 10.5 : 11);
      const clear = !phone || until - left > widthOf(scaleWords.up || scaleWords.down, wordsFont) + 8;
      if (clear && !(low && scaleWords.up && scaleWords.down)) {     // else no room for them beside the rest
        const at = left + (phone ? 5 : 10);
        // Shorter words where a block or its words stand in their way, as they can on the printed page.
        const fitting = (texts, y) => texts.find((text) => !taken.some(({ x0, y0, y1 }) => (
          x0 < at + widthOf(text, wordsFont) + 4 && y0 < y + 7 && y1 > y - 7))) || '';
        words(ctx, fitting([scaleWords.up, scaleWords.brief.up], top + 6), at, top + 6, wordsFont, INK2);
        words(ctx, fitting([scaleWords.down, scaleWords.brief.down], bottom - 7), at, bottom - 7, wordsFont, INK2);
      }
      ctx.restore();
    },
  };
}

// The line of equal chances under the blocks, and the words of each row of dots. The grid of the scale stops at the
// calendar: the rows of dots say their chance in words, and near the line they are spread to make room for each other.
function linesPlugin(laid, split) {
  return {
    id: 'outlookLines',
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const { left, right, top, bottom } = c.chartArea;
      const at = Math.round(c.scales.y.getPixelForValue(EVEN)) + 0.5;
      ctx.save();
      if (split) {
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(c.scales.x.right + 1, top - 4, right - c.scales.x.right + 4, bottom - top + 8);
      }
      ctx.strokeStyle = INK;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(left, at);
      ctx.lineTo(split ? c.scales.x.right : right, at);
      if (split && !laid.spread) {
        ctx.moveTo(c.scales.x.right + GAP - 4, at);
        ctx.lineTo(right, at);
      }
      ctx.stroke();
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      c.ctx.save();
      (split ? laid.rows : []).forEach((row) => {
        const x = c.scales.counties.getPixelForValue(row.end) + 10;
        const y = c.scales.y.getPixelForValue(row.at);
        const font = fontOf(ROW_WORDS, row.bold);
        if (!laid.spread) {                               // the line of equal chances stops at the words
          c.ctx.fillStyle = '#FFFFFF';
          c.ctx.fillRect(x - 3, y - 6, c.width - x + 3, 12);
        }
        words(c.ctx, row.text, x, y, font);
      });
      c.ctx.restore();
    },
  };
}

// What a row of dots says, the longest first: "4 counties, 40-50% (southeast)", or with the county the reader chose
// "Callaway and 110 more, 33-40%". The shorter ones are for rows with little room.
function rowTexts(step, n, name) {
  const who = name ? `${name}${n > 1 ? ` and ${n - 1} more` : ''}` : plural(n, 'county', 'counties');
  const full = step.side ? `${who}, ${step.lo}-${step.hi}%` : step.chance ? `${who} near normal (${step.lo}%)` : `${who}, equal chances`;
  return [...(step.where && !name ? [`${full} (${step.where})`] : []), full, who];
}

// Every county as a dot: one row of two lines of dots per step, at the height of the middle of its chance. Near normal
// and equal chances stand on the line, and rows that would touch are moved outward. With more rows than that leaves room for,
// they are spread evenly from top to bottom instead (spread). The dots are as large as the longest row and its words allow.
// Worked out again whenever the chart gets a new size. width, height: of the chart, px; min, max: the ends of the scale. x
// runs from 0 to 1.
function countyDots(file, view, place, { width, height, min, max, low }) {
  const px = (width - widthOf(EVEN_WORDS, fontOf(AXIS_FONT.size)) - 16) * (1 - CALENDAR_SHARE);   // 16 px: the padding
  const perPercent = (height - 38) / (max - min);    // 38 px: the days under the plot, and the padding
  const room = px - GAP - 14;                        // for a row of dots and its words
  const steps = file.steps[view];
  const rows = steps.map((step, index) => {
    const names = Object.keys(file.counties).filter((fips) => file.counties[fips][view] === index)
      .sort((a, b) => (a === place.fips) - (b === place.fips)       // the picked county is last, beside its name
        || place.counties.get(a).county.localeCompare(place.counties.get(b).county));
    const bold = names.at(-1) === place.fips;
    const font = fontOf(ROW_WORDS, bold);
    const across = Math.ceil(names.length / 2);
    const texts = rowTexts(step, names.length, bold ? place.counties.get(place.fips).county : '');
    const text = texts.find((t) => across * (low ? 4.2 : 5) + widthOf(t, font) <= room) || texts.at(-1);
    return { step, names, across, bold, text, most: (room - widthOf(text, font)) / across };
  }).filter((row) => row.names.length);
  const flat = rows.filter((row) => !row.step.side).sort((a, b) => (b.step.lo || 0) - (a.step.lo || 0));    // near normal first
  let pitch = Math.min(low ? 5.2 : 7, ...rows.map((row) => row.most));     // px from dot to dot
  const apart = Math.max(2 * pitch + 3, LABEL) / perPercent;               // from row to row, in percent of the scale
  const middle = (flat.length - 1) / 2;
  flat.forEach((row, i) => { row.at = EVEN + (middle - i) * apart; });
  const free = flat.length ? middle * apart + apart : (pitch + 2) / perPercent;       // from the line to the first row off it
  const next = { 1: EVEN + free, '-1': EVEN - free };
  rows.filter((row) => row.step.side).sort((a, b) => a.step.lo - b.step.lo).forEach((row) => {
    const { side, lo, hi } = row.step;
    const exact = heightOf(side, (lo + hi) / 2);
    row.at = side > 0 ? Math.max(exact, next[side]) : Math.min(exact, next[side]);
    next[side] = row.at + side * apart;
  });
  const [top, bottom] = [max + 6 / perPercent, min - 6 / perPercent];      // dots and words may reach 6 px past the scale
  const half = Math.max(pitch, LABEL / 2) / perPercent;
  const spread = rows.some((row) => row.at + half > top || row.at - half < bottom);
  if (spread) {
    const each = (top - bottom) / rows.length;
    pitch = Math.min(pitch, (each * perPercent - 1) / 2);
    [...rows].sort((a, b) => b.at - a.at).forEach((row, i) => { row.at = top - (i + 0.5) * each; });
  }
  const line = pitch / perPercent;                   // one line of dots, in percent of the scale
  const radius = (pitch - 1) / 2;
  const across = (i) => (GAP + radius + Math.floor(i / 2) * pitch) / px;
  return {
    radius,
    spread,
    dots: rows.flatMap((row) => row.names.map((fips, i) => ({ x: across(i), y: row.at + (0.5 - (i % 2)) * line, fips, step: row.step }))),
    rows: rows.map((row) => ({ at: row.at, end: across(row.names.length - 1), bold: row.bold, text: row.text })).sort((a, b) => b.at - a.at),
  };
}

// ------------------------------------------------------------------ words for screen readers, and the CSV
function summaryOf(file, view, own, other, normalLines) {
  const steps = file.steps[view];
  const counts = steps.map((step, index) => [step, Object.values(file.counties).filter((c) => c[view] === index).length]);
  const said = counts.map(([step, n]) => `${lower(withChance(step))} in ${plural(n, 'county', 'counties')}`).join('; ');
  return `A two-week calendar. ${own.days}: ${lower(withChance(own.step))}.`
    + (other ? ` ${other.days}: ${lower(withChance(other.step))}.` : '')
    + ` 33% means equal chances. ${normalLines ? `${normalLines.join(' ')}. ` : ''}By county for ${own.days}: ${said}.`;
}

function tableOf(file, view, place, own, other) {
  const rain = view.endsWith('p');
  const said = (fips, key) => {
    const index = (file.counties[fips] || {})[key];
    return Number.isInteger(index) ? [file.steps[key][index].words, file.steps[key][index].chance || 'equal chances'] : ['Not available', 'Not available'];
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
    if (!Number.isInteger(index) || !period.start || !period.end) {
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
  const today = todayInMissouri(file);
  if (own.last < today) {
    return { title: `${place.name}: ${what}`, empty: `The newest outlook is for ${own.days}, which has passed. See Sources.` };
  }
  const pair = item(PAIR[view]);
  const other = pair && pair.last >= today ? pair : null;
  const items = [own, other].filter(Boolean);
  const first = Math.min(today, ...items.map((i) => i.first));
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
  const brief = { up: up ? `Chance of ${ways[1]}` : '', down: down ? `Chance of ${ways[-1]}` : '' };
  const max = up || !down ? reach(1) : EVEN + (low || place.phone ? 26 : 15);
  const min = down ? EVEN - (reach(-1) - EVEN) : EVEN - 9;

  const normal = (file.normal[place.fips] || {})[view];
  const month = MONTH_NAMES[Number(isoOf(Math.floor((own.first + own.last) / 2)).slice(5, 7)) - 1];
  const normalText = normal === undefined ? null
    : rain ? [`Normal for ${own.days}:`, `about ${normal[1]}`] : [`Normal ${month} day:`, `high ${normal[0]}°F, low ${normal[1]}°F`];

  const perPercent = (place.height - 38) / (max - min);
  const dayWide = ((place.width - 90) * (place.phone ? 1 : CALENDAR_SHARE)) / days.length;
  const split = !place.phone;
  const layoutFor = ({ width, height }) => countyDots(file, view, place, { width, height, min, max, low });
  const laid = layoutFor(place);
  const { dots } = laid;       // the same counties in the same order at every size
  const radii = () => dots.map((dot) => laid.radius + (dot.fips === place.fips ? 1.5 : 0));
  const nameOf = (fips) => place.counties.get(fips).county_name;

  own.common = place.statewide && own.step.side !== 0 && isSplit(file, view);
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
        radius: radii(),
        hoverRadius: laid.radius + 1.5,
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
          const font = fontOf(AXIS_FONT.size);
          if (day === today + 1 && (widthOf('Today', font) + widthOf(date, font)) / 2 + 3 > dayWide) {
            return '';          // on the printed page "Today" needs the room
          }
          const full = `${weekday(day)} ${date}`;
          return day === today ? 'Today' : widthOf(full, font) + 2 <= dayWide ? full : date;
        },
      },
    },
    y: {
      min,
      max,
      afterBuildTicks: (scale) => {
        scale.ticks = [...(down ? [EVEN - 37, EVEN - 17] : []), EVEN, ...(up || !down ? [50, 70] : [])]
          .filter((v) => v >= min && v <= max && (v === EVEN || Math.abs(v - EVEN) * perPercent >= LABEL)).map((value) => ({ value }));
      },
      ticks: { callback: (v) => (v === EVEN ? (place.phone ? '33%' : EVEN_WORDS) : `${EVEN + Math.abs(v - EVEN)}%`) },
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
            Object.assign(c.data.datasets[1], { data: laid.dots, radius: radii(), hoverRadius: laid.radius + 1.5 });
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
          up: up && !place.phone ? `Chance it is ${ways[1]} than normal` : brief.up,
          down: down && !place.phone ? `Chance it is ${ways[-1]} than normal` : brief.down,
          brief,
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
  const kinds = new Set(file.steps[view].map(kindOf));
  const flat = !kinds.has('even') ? 'near normal' : !kinds.has('normal') ? 'equal chances' : 'no lean';
  const rows = [`on the line ${flat}`, ...(kinds.has(1) ? [`above ${ways[1]}`] : []), ...(kinds.has(-1) ? [`below ${ways[-1]}`] : [])];
  return {
    title: place.phone ? keepDates(title) : title,
    note: laid.spread ? '33% = equal chances. Dots are counties, one row per chance.'
      : kinds.has('normal') || kinds.has('even') ? `33% = equal chances. Dots are counties: ${rows.join(', ')}.`
      : `33% = equal chances of ${ways[-1]}, near normal and ${ways[1]}. Each dot is a county.`,
    summary: summaryOf(file, view, own, other, normalText),
    table: tableOf(file, view, place, own, other),
    config,
    placeOf: ({ datasetIndex, index }) => (datasetIndex ? { fips: dots[index].fips } : null),
    elementsOf: ({ fips }) => (split ? dots.flatMap((dot, index) => (dot.fips === fips ? [{ datasetIndex: 1, index }] : [])) : []),
  };
}
