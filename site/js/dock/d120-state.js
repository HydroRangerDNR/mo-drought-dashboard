// Rain, last 120 days against normal, statewide: the average of the state hides that some counties are far below normal
// and others far above. So the counties are put in the map's three groups by where they stand now (1 in or more below
// normal, 1 in or more above, or within 1 in), and the average gap of the first two is followed back through the 120
// days: brown grows down from the normal line, green up, in the map's own classes. The white-edged line is the average
// of all counties, the card's number at its end. d120.js calls this for Missouri; the values are explained there.
import { chartConfig, timeScale, refLine, dayNumber, isoOf, plural, shortDay, fixed, FONT_FAMILY, INK, NAVY } from './tools.js';
import { hourAndDay, startOf, runningTotals, gapFill, measure, plotHeight } from './rain-days.js';

const NEAR = 1;            // inches: the map's middle class, "Within 1 in"
const CLOSED = 0.5;        // inches between the widest gap and the gap now that are worth telling
const LINE_PX = 13;        // height of a line of words to the right of the plot
const ROOMY = 80;          // px: a lower plot has no room for the words under the widest gap

const side = (gap) => (gap < 0 ? 'below' : 'above');
const amount = (gap, digits = 1) => `${Number(Math.abs(gap).toFixed(digits))} in`;
const gapText = (gap, digits) => (Math.abs(gap) < 0.05 ? 'about normal' : `${amount(gap, digits)} ${side(gap)}`);
const countOf = (n) => plural(n, 'county', 'counties');

// "68 counties are behind normal rain by 4.6 in on average, 31 are ahead by 5.4 in".
function titleOf(below, above, days) {
  const say = (group, word, first) => `${first ? countOf(group.count) : group.count} ${group.count === 1 ? 'is' : 'are'} ${word} `
    + `${first ? 'normal rain ' : ''}by ${fixed(Math.abs(group.gaps[group.gaps.length - 1]), 1)} in${first && group.count > 1 ? ' on average' : ''}`;
  if (below && above) {
    return `${say(below, 'behind', true)}, ${say(above, 'ahead', false)}`;
  }
  return below || above ? say(below || above, below ? 'behind' : 'ahead of', true)
    : `Every county is within ${NEAR} in of normal rain for the last ${days} days`;
}

// The words to the right of the plot, one line each at the height of what it names, moved apart where they would touch;
// and the day the counties now below normal were furthest below, when they have made up some of it.
function labels(ends, widest, phone) {
  return {
    id: 'stateLabels',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { right, top, bottom }, scales: { x, y } } = c;
      ctx.save();
      ctx.font = `600 11px ${FONT_FAMILY}`;
      ctx.fillStyle = INK;
      ctx.textBaseline = 'middle';
      const spots = ends.map((e) => ({ ...e, at: y.getPixelForValue(e.gap) })).sort((a, b) => a.at - b.at);
      spots.forEach((spot, i) => { spot.at = Math.max(spot.at, i ? spots[i - 1].at + LINE_PX : top + LINE_PX / 2); });
      [...spots].reverse().forEach((spot, i, all) => {
        spot.at = Math.min(spot.at, i ? all[i - 1].at - LINE_PX : bottom - LINE_PX / 2);
      });
      spots.forEach((spot) => ctx.fillText(phone ? spot.short : spot.text, right + 7, spot.at));
      if (widest) {
        const at = x.getPixelForValue(widest.day);
        const y0 = y.getPixelForValue(0);
        const y1 = y.getPixelForValue(widest.gap);
        measure(ctx, at, y0, y1);
        ctx.textAlign = 'center';
        ctx.fillText(`Widest: ${amount(widest.gap)}, ${shortDay(isoOf(widest.day))}`, at, y1 + LINE_PX / 2 + 3);
      }
      ctx.restore();
    },
  };
}

export function buildState(place, file) {
  const state = file ? runningTotals(file, place.fips) : [];
  if (state.length < 2) {
    return { title: 'Missouri: rain of the last 120 days against normal', empty: 'No daily rain yet.' };
  }
  const classes = place.meta.view_classes.d120;
  const newest = state.length - 1;
  const counties = [...place.counties.keys()].map((fips) => runningTotals(file, fips)).filter((t) => t.length === state.length);
  // One group: how many counties, and their average gap on each day.
  const group = (test) => {
    const members = counties.filter((totals) => test(totals[newest].gap));
    return members.length ? { count: members.length,
      gaps: state.map((_, i) => members.reduce((sum, totals) => sum + totals[i].gap, 0) / members.length) } : null;
  };
  const below = group((gap) => gap <= -NEAR);
  const above = group((gap) => gap >= NEAR);
  const near = counties.length - (below ? below.count : 0) - (above ? above.count : 0);
  const first = dayNumber(file.days[0]);
  const pointsOf = (gaps) => [{ day: first, gap: 0, zero: 0 }, ...gaps.map((gap, i) => ({ day: state[i].day, gap, zero: 0, i }))];
  const all = state.map((t) => t.gap);
  const low = below && below.gaps.reduce((best, gap, i) => (gap < best.gap ? { gap, day: state[i].day } : best), { gap: 0 });
  const widest = low && low.gap <= below.gaps[newest] - CLOSED && plotHeight(place) >= ROOMY ? low : null;
  const seen = [...all, ...(below ? below.gaps : []), ...(above ? above.gaps : [])];
  const least = Math.min(-NEAR, ...seen);
  const most = Math.max(NEAR, ...seen);
  const step = [1, 2, 4, 5, 10, 20].find((s) => (most - least) / s <= 4) || 20;
  const line = (gaps, style) => ({
    type: 'line', data: pointsOf(gaps).map((p) => ({ x: p.day, y: p.gap, i: p.i })), pointRadius: 0, pointHoverRadius: 0, ...style,
  });
  const groups = [[above, classes[classes.length - 1][0], 'above'], [below, classes[0][0], 'below']].filter(([g]) => g);
  const ends = [{ gap: all[newest], text: `Average ${gapText(all[newest], 2)}`, short: amount(all[newest], 2) },
    ...groups.map(([g, , word]) => ({ gap: g.gaps[newest], text: `${amount(g.gaps[newest])} ${word}`, short: amount(g.gaps[newest]) }))];
  return {
    title: titleOf(below, above, state.length),
    note: `NWS rain. ${near ? `${near} within ${NEAR} in of normal` : 'Grouped as they stand now'}`,
    key: [...groups.map(([g, color, word], i) => ({ color, text: `${i ? g.count : countOf(g.count)} ${word}${place.phone ? '' : ' normal'}` })),
      { color: NAVY, text: 'Average of all', mark: 'line' }],
    summary: `Average gap between rain and normal rain, day by day for ${state.length} days. `
      + groups.map(([g, , word]) => `${countOf(g.count)} now 1 in or more ${word} normal: ${gapText(g.gaps[newest])} on average. `).join('')
      + `All counties: ${gapText(all[newest], 2)}.`,
    table: {
      columns: ['to the morning of', ...['all counties', 'counties now below', 'counties now above'].map((who) => `${who}, in from normal`)],
      rows: state.map((t, i) => [isoOf(t.day),
        ...[all, below && below.gaps, above && above.gaps].map((gaps) => (gaps ? Number(gaps[i].toFixed(2)) : null))]),
    },
    config: chartConfig({
      type: 'line',
      datasets: [
        line(all, { borderColor: NAVY, borderWidth: 2 }),
        line(all, { borderColor: '#FFFFFF', borderWidth: 4.5 }),     // under it, so it shows on the dark fills
      ],
      x: timeScale(first, state[newest].day),
      y: {
        min: least - (widest ? ((most - least) * (LINE_PX + 4)) / (plotHeight(place) - LINE_PX - 4) : 0),     // room for its words
        max: most * 1.08,
        ticks: { callback: (v) => (v === 0 ? 'Normal' : `${Math.abs(v)} in ${side(v)}`) },
        afterBuildTicks: (scale) => {
          scale.ticks = [-2, -1, 0, 1, 2].map((n) => ({ value: n * step })).filter(({ value }) => value >= least && value <= most);
        },
      },
      tooltip: {
        filter: (item) => item.datasetIndex === 0 && item.raw.i !== undefined,
        callbacks: {
          title: (items) => (items.length ? `By ${hourAndDay(startOf(isoOf(state[items[0].raw.i].day)))}` : ''),
          label: ({ raw: { i } }) => [...groups.map(([g, , word]) => `The ${countOf(g.count)} now ${word} normal: ${gapText(g.gaps[i])}`),
            `Average of all counties: ${gapText(all[i], i === newest ? 2 : 1)}`],
        },
      },
      padding: { right: place.phone ? 52 : 134 },
      plugins: [
        ...groups.map(([g]) => ({ ...gapFill(pointsOf(g.gaps), 'gap', 'zero', classes), id: `fill-${g.count}-${g === below}` })),
        refLine({ value: 0, color: INK }),
        labels(ends, widest, place.phone),
      ],
    }),
  };
}
