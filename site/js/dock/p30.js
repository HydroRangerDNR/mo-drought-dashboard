// Rain, last 30 days, % of normal: is rain keeping up? Weekly bars that grow up from normal (100%) in green when the 30
// days before the week were wetter than normal and down in brown when they were drier, in the map's own classes, so a
// dry spell reads as a run of brown below the line; the longest one is measured. Values: the pipeline's weekly rain
// history (chart.json "Rain", PRISM; the map and the cards use NWS rain).
import { chartConfig, timeScale, refLine, dayNumber, shortDay, FONT_FAMILY, INK, NAVY } from './tools.js';
import { amountLabels } from './rain-days.js';

export const files = ['chart.json'];

const NAME = '30-day rain, % of normal';
const NORMAL = 100;
const DRY = 90;    // % of normal: below the map's "near normal" class
const TOP = 250;   // % of normal: a very wet month in a dry season would flatten every other bar; taller bars are cut
                   // here, with the number on the tallest
const LONG_RUN = 4;                          // dry weeks in a row that are worth measuring
const LIMITS = [25, 50, 75, 90, 110, 150];   // where the map's classes begin (K_BREAKS["p30"] in the pipeline)
const classOf = (value) => LIMITS.filter((limit) => value >= limit).length;

// The longest run of weeks drier than normal, the newest of equal ones: { from, to, weeks } (indexes, to included).
function longestDryRun(values) {
  let best = { from: 0, to: -1, weeks: 0 };
  let from = null;
  values.forEach((v, i) => {
    if (!Number.isFinite(v) || v >= DRY) {
      from = null;
      return;
    }
    from = from === null ? i : from;
    if (i - from + 1 >= best.weeks) {
      best = { from, to: i, weeks: i - from + 1 };
    }
  });
  return best;
}

// The run measured on the empty side of the normal line, above its brown bars.
function dryRunMark(x0, x1, weeks) {
  return {
    id: 'dryRun',
    afterDatasetsDraw(c) {
      const { ctx, scales: { x, y } } = c;
      const left = x.getPixelForValue(x0) + 2;
      const right = x.getPixelForValue(x1) - 2;
      const at = Math.round(y.getPixelForValue(NORMAL)) - 7.5;
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(left, at + 4);
      ctx.lineTo(left, at);
      ctx.lineTo(right, at);
      ctx.lineTo(right, at + 4);
      ctx.stroke();
      ctx.fillStyle = NAVY;
      ctx.font = `600 11.5px ${FONT_FAMILY}`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      const text = [`${weeks} weeks below normal`, `${weeks} weeks`].find((words) => ctx.measureText(words).width <= right - left + 8);
      if (text) {
        ctx.fillText(text, (left + right) / 2, at - 3);
      }
      ctx.restore();
    },
  };
}

export function build(place, [charts]) {
  const rain = charts && charts.Rain;
  const values = rain && ((rain.places || {})[place.fips] || {})[NAME];
  const seen = (values || []).filter(Number.isFinite);
  if (!seen.length) {
    return { title: `${place.name}: 30-day rain compared with normal`, empty: 'No rain history for this place yet.' };
  }
  const classes = place.meta.view_classes.p30;   // the map's own [[color, label], ...]
  const { weeks } = rain;
  const starts = weeks.map(dayNumber);
  const first = starts[0];
  const last = starts[starts.length - 1] + 7;
  const dry = seen.filter((v) => v < DRY).length;
  const run = longestDryRun(values);
  const long = run.weeks >= LONG_RUN;
  const lasting = run.to === values.length - 1;
  const cut = values.some((v) => v > TOP);
  const high = Math.min(TOP, Math.max(150, Math.ceil(Math.max(...seen) / 50) * 50));
  const colors = values.map((v) => (Number.isFinite(v) ? classes[classOf(v)][0] : '#FFFFFF'));
  return {
    title: `${place.name} was drier than normal in ${dry} of the last ${seen.length} weeks`
      + `${long ? `, ${lasting ? `the last ${run.weeks}` : run.weeks === dry ? 'all' : `${run.weeks} of them`} in a row` : ''}`,
    note: 'Each bar: rain in the 30 days before the week, PRISM data. The map uses NWS rain',
    key: [{ color: classes[2][0], text: 'Drier than normal' }, { color: classes[5][0], text: 'Wetter than normal' }],
    summary: `Weekly bars, ${shortDay(weeks[0])} to ${shortDay(weeks[weeks.length - 1])}. Lowest ${Math.round(Math.min(...seen))}%, `
      + `highest ${Math.round(Math.max(...seen))}%, latest ${Math.round(seen[seen.length - 1])}% of normal.`
      + `${long ? ` Longest dry run: ${run.weeks} weeks, ${shortDay(weeks[run.from])} to ${shortDay(weeks[run.to])}.` : ''}`,
    table: { columns: ['week', NAME], rows: weeks.map((w, i) => [w, values[i]]) },
    config: chartConfig({
      datasets: [{
        data: weeks.map((w, i) => ({
          x: starts[i] + 3.5, y: Number.isFinite(values[i]) ? [NORMAL, Math.min(values[i], TOP)] : null, v: values[i], w,
        })),
        backgroundColor: colors,
        hoverBackgroundColor: colors,
        hoverBorderColor: NAVY,
        hoverBorderWidth: 1.5,
        barPercentage: 1,
        categoryPercentage: 0.88,
        borderRadius: 1.5,
        minBarLength: 2,
      }],
      x: timeScale(first, last),
      y: {
        min: 0,
        max: cut ? TOP + 45 : high,     // room for the numbers of the bars that are cut
        ticks: { callback: (v) => (v === NORMAL ? 'Normal' : `${v}%`) },
        afterBuildTicks: (scale) => { scale.ticks = [0, NORMAL, high].map((value) => ({ value })); },
      },
      tooltip: {
        filter: (item) => Number.isFinite(item.raw.v),
        callbacks: {
          title: (items) => (items.length ? `30 days to ${shortDay(items[0].raw.w)}` : ''),
          label: (item) => [`${Math.round(item.raw.v)}% of normal`, classes[classOf(item.raw.v)][1]],
        },
      },
      plugins: [
        refLine({ value: NORMAL, color: INK }),
        ...(long ? [dryRunMark(starts[run.from], starts[run.to] + 7, run.weeks)] : []),
        amountLabels(values.map((v, i) => ({ x: starts[i] + 3.5, y: Math.min(v, TOP), v })).filter((b) => b.v > TOP)
          .sort((a, b) => b.v - a.v).map((b) => ({ ...b, text: `${Math.round(b.v)}%` }))),
      ],
    }),
  };
}
