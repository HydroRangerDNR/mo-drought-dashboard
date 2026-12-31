// Rain, last 30 days, % of normal: is rain keeping up? One bar a week for a year. Each is the rain of the 30 days before
// its date: it grows up from normal (100%) in green when they were wetter than normal and down in brown when they were
// drier, in the map's own classes, so a dry spell reads as a run of brown below the line. The latest and the longest dry
// run are measured. Values: NWS rain, the map's source (dock/p30.json, pipeline/features/g_rain.py); the last bar is the
// card's number; statewide the mean of the counties.
import { chartConfig, timeScale, refLine, dayNumber, plural, shortDay, FONT_FAMILY, INK, NAVY } from './tools.js';
import { amountLabels, plotHeight } from './rain-days.js';

export const files = ['dock/p30.json'];

const NORMAL = 100;
const DRY = 90;      // % of normal: the map's "near normal" class runs from here ...
const WETTER = 110;  // ... to here
const TOP = 250;     // % of normal: a very wet month in a dry season would flatten every other bar; taller bars are cut
                     // here, with the number on the tallest
const LABEL_PX = 17;                         // px above a cut bar for its number
const LONG_RUN = 4;                          // dry weeks in a row that are worth measuring
const RECENT = 13;                           // weeks: how long the title still tells of a dry run that is over
const LIMITS = [25, 50, 75, 90, 110, 150];   // where the map's classes begin (K_BREAKS["p30"] in the pipeline)
const classOf = (value) => LIMITS.filter((limit) => value >= limit).length;

// Every run of weeks drier than normal: [{ from, to, weeks }] (indexes, to included). A week without data ends a run.
function dryRuns(values) {
  const runs = [];
  values.forEach((v, i) => {
    if (!Number.isFinite(v) || v >= DRY) {
      return;
    }
    const run = runs[runs.length - 1];
    if (run && run.to === i - 1) {
      run.to = i;
      run.weeks += 1;
    } else {
      runs.push({ from: i, to: i, weeks: 1 });
    }
  });
  return runs;
}

// Is rain keeping up now, since when, and what went before.
function titleOf(place, weeks, values, runs) {
  const start = `30-day rain in ${place.name}`;
  const newest = values.length - 1;
  const run = runs[runs.length - 1];
  if (!run) {
    return `${start} has kept up with normal ${values.every(Number.isFinite) ? `for all ${values.length} weeks` : 'in every week with data'}`;
  }
  if (run.to === newest) {
    const dry = runs.reduce((sum, { weeks: n }) => sum + n, 0);
    if (run.weeks < LONG_RUN) {
      return `${start} is below normal${dry > run.weeks ? ` again, as in ${dry} of the last ${values.length} weeks` : ''}`;
    }
    return `${start} has been below normal for ${run.from ? `${run.weeks} weeks, since ${shortDay(weeks[run.from])}` : `all ${run.weeks} weeks`}`;
  }
  if (!values.slice(run.to + 1).every(Number.isFinite)) {
    return `${start} was last known below normal on ${shortDay(weeks[run.to])}`;
  }
  const since = shortDay(weeks[run.to + 1]);
  return run.weeks >= LONG_RUN && newest - run.to <= RECENT ? `${start} has kept up since ${since}, after ${run.weeks} weeks below normal`
    : `${start} has kept up with normal since ${since}`;
}

// A dry run measured on the empty side of the normal line, above its brown bars, with the first of the texts that fits.
function runMark(x0, x1, texts) {
  return {
    id: `dryRun-${x0}`,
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
      const text = texts.find((words) => ctx.measureText(words).width <= right - left + 8);
      if (text) {
        ctx.fillText(text, (left + right) / 2, at - 3);
      }
      ctx.restore();
    },
  };
}

export function build(place, [file]) {
  const values = (file && file.percent[place.fips]) || [];
  const seen = values.filter(Number.isFinite);
  if (!seen.length) {
    return { title: `${place.name}: 30-day rain compared with normal`, empty: 'No rain history for this place yet.' };
  }
  const classes = place.meta.view_classes.p30;   // the map's own [[color, label], ...]
  const { weeks } = file;
  const ends = weeks.map(dayNumber);
  const runs = dryRuns(values);
  const longest = runs.reduce((best, run) => (!best || run.weeks >= best.weeks ? run : best), null);
  const measured = [...new Set([longest, runs[runs.length - 1]])].filter((run) => run && run.weeks >= LONG_RUN);
  const weeksOf = (run) => `${run.weeks} weeks${run.from ? '' : ' or more'}`;     // it may have begun before the chart does
  const dry = seen.filter((v) => v < DRY).length;
  const wet = seen.filter((v) => v >= WETTER).length;
  const near = seen.length - dry - wet;
  const cut = values.some((v) => v > TOP);
  const high = Math.min(TOP, Math.max(150, Math.ceil(Math.max(...seen) / 50) * 50));
  const plot = plotHeight(place);
  const colors = values.map((v) => (Number.isFinite(v) ? classes[classOf(v)][0] : '#FFFFFF'));
  return {
    title: titleOf(place, weeks, values, runs),
    note: 'A bar is the 30 days before its date. NWS, as on the map',
    key: [{ color: classes[2][0], text: `Below normal: ${plural(dry, 'week')}` }, { color: classes[4][0], text: `Near: ${near}` },
      { color: classes[5][0], text: `Above: ${wet}` }],
    summary: `One bar a week, ${shortDay(weeks[0])} to ${shortDay(weeks[weeks.length - 1])}, each the rain of the 30 days before it. `
      + `Lowest ${Math.min(...seen)}%, highest ${Math.max(...seen)}%, latest ${seen[seen.length - 1]}% of normal. `
      + `Below normal in ${dry} of ${seen.length} weeks.${longest && longest.weeks >= LONG_RUN
        ? ` Longest dry run: ${weeksOf(longest)}, ${shortDay(weeks[longest.from])} to ${shortDay(weeks[longest.to])}.` : ''}`,
    table: { columns: ['30 days to the morning of', 'rain, % of normal'], rows: weeks.map((w, i) => [w, values[i]]) },
    config: chartConfig({
      datasets: [{
        data: values.map((v, i) => ({ x: ends[i] - 3.5, y: Number.isFinite(v) ? [NORMAL, Math.min(v, TOP)] : null, v, i })),
        backgroundColor: colors,
        hoverBackgroundColor: colors,
        hoverBorderColor: NAVY,
        hoverBorderWidth: 1.5,
        barPercentage: 1,
        categoryPercentage: 0.88,
        borderRadius: 1.5,
        minBarLength: 2,
      }],
      x: timeScale(ends[0] - 7, ends[ends.length - 1]),
      y: {
        min: 0,
        max: cut ? TOP * (plot / Math.max(plot - LABEL_PX, 20)) : high,
        ticks: { callback: (v) => (v === NORMAL ? 'Normal' : `${v}%`) },
        afterBuildTicks: (scale) => { scale.ticks = [0, NORMAL, high].map((value) => ({ value })); },
      },
      tooltip: {
        filter: (item) => Number.isFinite(item.raw.v),
        callbacks: {
          title: (items) => (items.length ? `30 days to ${shortDay(weeks[items[0].raw.i])}` : ''),
          label: ({ raw: { v, i } }) => [`${v}% of normal${place.statewide ? ' on average' : ''}`,
            place.statewide ? `${plural(file.dry[i], 'county', 'counties')} below ${DRY}%`
              : v < DRY ? 'Below normal' : v < WETTER ? 'Near normal' : 'Above normal'],
        },
      },
      plugins: [
        refLine({ value: NORMAL, color: INK }),
        ...measured.map((run) => runMark(ends[run.from] - 7, ends[run.to], [`${weeksOf(run)} below normal`, weeksOf(run), `${run.weeks} weeks`])),
        amountLabels(values.map((v, i) => ({ x: ends[i] - 3.5, y: Math.min(v, TOP), v })).filter((b) => b.v > TOP)
          .sort((a, b) => b.v - a.v).map((b) => ({ ...b, text: `${b.v}%` }))),
      ],
    }),
  };
}
