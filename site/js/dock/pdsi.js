// Palmer index: how long has this been building? One column per month for the last five years (longer when the spell
// going on now is), side by side with no gaps, down from normal (0) when the month was drier and up when it was wetter,
// in the map's own classes. A drought reads as one pit that deepens month by month, and a bracket over each spell
// counts its months in a row, so the one going on now can be held against the ones before it. Values, spells and the
// count behind the title are the pipeline's (dock/pdsi.json, pipeline/features/g_palmer.py); statewide is the average
// of the counties, the number in the view's headline.
import { chartConfig, refLine, plural, fixed, INK, INK2, AXIS_FONT, FONT_FAMILY } from './tools.js';
import { monthName } from '../text.js';

export const files = ['dock/pdsi.json'];

const MONTHS_SHOWN = 60;
const MIN_BRACKET_PX = 10; // a bracket narrower than this is a blot
const LEAD_IN = 6;         // months shown before a spell longer than the five years, so its start is in the picture
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
  'November', 'December'];
// The scale's words at the class edges they stand for (-2 or lower is dry, -4 or lower extremely dry).
const SCALE_WORDS = { 4: '+4', 2: 'Wet +2', 0: 'Normal 0', '-2': 'Dry -2', '-4': 'Extremely dry -4' };
const SHORT_WORDS = { 4: '+4', 2: 'Wet', 0: 'Normal', '-2': 'Dry', '-4': 'Extreme' };

// The class of a value (index into the map's classes): the dry classes include their edge (-4 is extremely dry), the
// wet ones begin at theirs (+1 is slightly wet), as in the pipeline's palmer_words.
function classOf(v) {
  if (v < 0) {
    return Math.max(0, 4 - Math.floor(-v));
  }
  return v < 1 ? 4 : v < 2 ? 5 : 6;
}

const signed = (v) => `${v < 0 ? '' : '+'}${fixed(v, 2)}`;

// "slightly dry" from the map's class label "-2 to -1: slightly dry".
const wordsOf = (classes, v) => classes[classOf(v)][1].split(': ').pop();

function monthAt(first, i) {
  const n = Number(first.slice(0, 4)) * 12 + Number(first.slice(5, 7)) - 1 + i;
  return { year: Math.floor(n / 12), month: n % 12 };
}

// before: the spell that ended the month before the latest one, if any.
function titleOf(who, now, month, before) {
  if (now.side === 'near') {
    return now.months > 1 ? `${who} has been near normal for ${now.months} months in a row`
      : `${who} came back to near normal in ${month}`;
  }
  if (now.months === 1) {
    return `${who} turned ${now.words} in ${month}`
      + (before ? ` after ${plural(before.months, 'month')} ${before.side === 'dry' ? 'drier' : 'wetter'} than normal` : '');
  }
  return `${who}: ${now.side === 'dry' ? 'drier' : 'wetter'} than normal ${now.months} months in a row, `
    + `${now.words === 'near normal' ? 'but ' : ''}${now.words} in ${month}`;
}

// A bracket along each spell, on the empty side of the normal line, with how many months in a row it lasted: bold for the
// spell going on now, with its start. A label too long for its spell is shortened; an earlier spell with no room for
// one gets no bracket either.
function spellBrackets(spells) {
  return {
    id: 'pdsiSpells',
    afterDatasetsDraw(c) {
      const { left } = c.chartArea;
      const { x: xs, y: ys } = c.scales;
      const { ctx } = c;
      const zero = ys.getPixelForValue(0);
      ctx.save();
      spells.forEach(({ from, to, months, side, since, now }) => {
        const a = Math.max(left, xs.getPixelForValue(from)) + 1.5;
        const b = xs.getPixelForValue(to + 1) - 1.5;
        ctx.font = `${now ? 700 : 400} ${now ? 12 : 11}px ${FONT_FAMILY}`;
        const text = [...(now ? [`${plural(months, 'month')} in a row, since ${since}`, `${plural(months, 'month')} in a row`]
          : []), plural(months, 'month'), `${months} mo`].find((t) => ctx.measureText(t).width <= b - a);
        if (!text && (!now || b - a < MIN_BRACKET_PX)) {
          return;
        }
        const away = side === 'dry' ? -1 : 1;      // up over a dry spell, down under a wet one
        const y = Math.round(zero + away * 5) + 0.5;
        ctx.strokeStyle = now ? INK : INK2;
        ctx.lineWidth = now ? 2 : 1;
        ctx.beginPath();
        ctx.moveTo(a, from < 0 ? y : y - away * 3);   // no end mark where the spell began before the picture
        ctx.lineTo(a, y);
        ctx.lineTo(b, y);
        ctx.lineTo(b, y - away * 3);
        ctx.stroke();
        if (text) {
          ctx.fillStyle = now ? INK : INK2;
          ctx.textAlign = 'center';
          ctx.textBaseline = side === 'dry' ? 'bottom' : 'top';
          ctx.fillText(text, (a + b) / 2, y + away * 3);
        }
      });
      ctx.restore();
    },
  };
}

export function build(place, [data]) {
  const own = data && data.places[place.fips];
  const who = place.statewide ? 'Missouri' : place.name;
  if (!own) {
    return { title: `${who}: Palmer index by month`, empty: 'No monthly Palmer index for this place yet.' };
  }
  const { now } = own;
  const classes = place.meta.view_classes.pdsi;
  const shown = Math.min(own.values.length, Math.max(MONTHS_SHOWN, now.side === 'near' ? 0 : now.months + LEAD_IN));
  const cut = own.values.length - shown;
  const values = own.values.slice(cut);
  const monthOf = (i) => monthAt(data.first, cut + i);
  const label = (i) => `${monthName(monthOf(i).month)} ${monthOf(i).year}`;
  const latest = values[shown - 1];
  const month = MONTHS[monthOf(shown - 1).month];
  const spells = own.spells.map(([a, b]) => ({ from: a - cut, to: b - cut, months: b - a + 1,
    side: own.values[b] < 0 ? 'dry' : 'wet', since: label(a - cut), now: b === own.values.length - 1 }))
    .filter((s) => s.to >= 0);
  const spellAt = (i) => spells.find((s) => i >= s.from && i <= s.to);
  const seen = values.filter(Number.isFinite);
  const low = Math.min(...seen);
  const high = Math.max(...seen);
  const words = place.phone ? SHORT_WORDS : SCALE_WORDS;

  return {
    title: titleOf(who, now, month, spells.find((s) => s.to === shown - 2)),
    note: place.statewide ? 'By month: the average of the county values (NOAA). 0 is normal for the place and season'
      : 'By month (NOAA). 0 is normal for the place and season',
    summary: `One column per month, ${label(0)} to ${label(shown - 1)}, down for drier than normal and up for wetter. Lowest `
      + `${signed(low)} in ${label(values.indexOf(low))}, highest ${signed(high)} in ${label(values.indexOf(high))}, latest `
      + `${signed(latest)}, ${wordsOf(classes, latest)}.`,
    table: { columns: ['month', 'Palmer index'],
      rows: values.map((v, i) => [`${monthOf(i).year}-${String(monthOf(i).month + 1).padStart(2, '0')}`, v]) },
    config: chartConfig({
      datasets: [{
        data: values.map((v, i) => ({ x: i + 0.5, y: Number.isFinite(v) ? v : null, i })),
        backgroundColor: values.map((v) => (Number.isFinite(v) ? classes[classOf(v)][0] : '#FFFFFF')),
        barPercentage: 1,
        categoryPercentage: 1,
      }],
      x: {
        type: 'linear',
        min: 0,
        max: shown,
        offset: false,
        afterBuildTicks: (scale) => {
          // each January, and the latest month at the end
          scale.ticks = [...values.keys()].filter((i) => monthOf(i).month === 0 && i < shown - 3).concat(shown - 0.5)
            .map((value) => ({ value }));
        },
        ticks: { callback: (i) => (Number.isInteger(i) ? String(monthOf(i).year) : monthName(monthOf(shown - 1).month)) },
      },
      y: {
        min: Math.min(-4.6, low - 0.3),
        max: Math.max(2.6, high + 0.3),
        afterBuildTicks: (scale) => {
          scale.ticks = [-4, -2, 0, 2, 4].filter((v) => v <= scale.max).map((value) => ({ value }));
        },
        // a low dock (a short laptop window) sets the scale's words 11 px apart: a size smaller there, so they never touch
        ticks: { callback: (v) => words[v], font: ({ chart }) => ({ ...AXIS_FONT, size: chart.height < 95 ? 10 : 11 }) },
      },
      tooltip: {
        filter: (item, index) => index === 0 && Number.isFinite(values[item.raw.i]),
        callbacks: {
          title: (items) => (items.length ? label(items[0].raw.i) : ''),
          label: ({ raw: { i } }) => {
            const spell = spellAt(i);
            return [`${signed(values[i])}, ${wordsOf(classes, values[i])}`,
              spell ? `Month ${i - spell.from + 1} of a ${spell.side} spell` : ''];
          },
        },
      },
      plugins: [refLine({ value: 0, color: INK }), spellBrackets(spells)],
    }),
  };
}
