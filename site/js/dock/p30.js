// Rain, last 30 days, % of normal: is rain keeping up? Weekly bars that grow up from normal (100%) in green when the 30
// days before the week were wetter than normal and down in brown when they were drier, in the map's own classes, so a
// dry spell reads as a run of brown below the line. Values: the pipeline's weekly rain history (chart.json "Rain").
import { chartConfig, timeScale, refLine, dayNumber, shortDay, INK } from './tools.js';

export const files = ['chart.json'];

const NAME = '30-day rain, % of normal';
const NORMAL = 100;
const TOP = 250;   // % of normal: a very wet month in a dry season would flatten every other bar; taller bars are cut here
const LIMITS = [25, 50, 75, 90, 110, 150];   // where the map's classes begin (K_BREAKS["p30"] in the pipeline)
const classOf = (value) => LIMITS.filter((limit) => value >= limit).length;

export function build(place, [charts]) {
  const rain = charts && charts.Rain;
  const values = rain && ((rain.places || {})[place.fips] || {})[NAME];
  const seen = (values || []).filter(Number.isFinite);
  if (!seen.length) {
    return { title: `${place.name}: 30-day rain compared with normal`, empty: 'No rain history for this place yet.' };
  }
  const classes = place.meta.view_classes.p30;   // the map's own [[color, label], ...]
  const weeks = rain.weeks;
  const first = dayNumber(weeks[0]);
  const last = dayNumber(weeks[weeks.length - 1]) + 7;
  const dry = seen.filter((v) => v < 90).length;
  const high = Math.min(TOP, Math.max(150, Math.ceil(Math.max(...seen) / 50) * 50));
  const who = place.statewide ? 'Missouri' : place.name;
  return {
    title: `${who} was drier than normal in ${dry} of the last ${seen.length} weeks`,
    note: 'Each bar: rain in the 30 days before the week, against normal (100%)',
    key: [{ color: classes[2][0], text: 'Drier than normal' }, { color: classes[5][0], text: 'Wetter than normal' }],
    summary: `Weekly bars, ${shortDay(weeks[0])} to ${shortDay(weeks[weeks.length - 1])}. Lowest ${Math.round(Math.min(...seen))}%, `
      + `highest ${Math.round(Math.max(...seen))}%, latest ${Math.round(seen[seen.length - 1])}% of normal.`,
    table: { columns: ['week', NAME], rows: weeks.map((w, i) => [w, values[i]]) },
    config: chartConfig({
      datasets: [{
        data: weeks.map((w, i) => ({
          x: dayNumber(w) + 3.5, y: Number.isFinite(values[i]) ? [NORMAL, Math.min(values[i], TOP)] : null, v: values[i], w,
        })),
        backgroundColor: weeks.map((w, i) => (Number.isFinite(values[i]) ? classes[classOf(values[i])][0] : '#FFFFFF')),
        barPercentage: 1,
        categoryPercentage: 0.88,
        borderRadius: 1.5,
        minBarLength: 2,
      }],
      x: timeScale(first, last),
      y: {
        min: 0,
        max: high,
        ticks: { stepSize: 50, callback: (v) => (v === 0 || v === NORMAL || v === high ? `${v}%` : '') },
      },
      tooltip: {
        filter: (item) => Number.isFinite(item.raw.v),
        callbacks: {
          title: (items) => (items.length ? `30 days to ${shortDay(items[0].raw.w)}` : ''),
          label: (item) => [`${Math.round(item.raw.v)}% of normal`, classes[classOf(item.raw.v)][1]],
        },
      },
      plugins: [refLine({ value: NORMAL, label: place.phone ? '' : 'Normal', color: INK })],
    }),
  };
}
