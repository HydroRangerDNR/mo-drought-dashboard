// Evaporative demand: is the air's thirst speeding up? A ladder of the same index over eight lengths of time that all
// end on the same day, from the past 12 months at the left to the past week at the right. Each bead holds the number of
// years in 100 that were less thirsty at this time of year, in the map's own class color, and stands on that class's
// step. A line that climbs to the right means the air is drying things faster than before, which is how a fast-forming
// (flash) drought begins; one that falls means it is easing.
// The eight periods overlap, so only the step from the past 4 weeks to the past week is drawn as a trend (a heavy line);
// the longer ones are joined by a thin, light line. The date they all end on is in the note, on a phone in the key.
// With the beads: statewide, a bar beside each from the lowest county to the highest; for a county, the Missouri average.
// Values: pipeline/features/g_soil.py (dock/eddi.json), NOAA's index for each length of time; the map is the 2-week one.
import { chartConfig, bands, shortDay, textOn, INK, INK2, AXIS_FONT, FONT_FAMILY } from './tools.js';

export const files = ['dock/eddi.json'];

const STATEWIDE = '29000';
const LIMITS = [0, 20, 80, 90, 95, 98, 100];   // percentiles where the map's classes begin, lowest class first
const STEPS = ['Low', 'Near normal', 'Top 20%', 'Top 10%', 'Top 5%', 'Top 2% of years'];
const STEPS_SHORT = ['Low', 'Normal', 'Top 20%', 'Top 10%', 'Top 5%', 'Top 2%'];
const HIGH = 80;                               // where the map's "high" classes begin
const MAP_WINDOW = '2 weeks';                  // the length of time the map shows
const RECENT = 3;                              // the last beads (past 4 weeks, 2 weeks, week), the trend the title names
const WIDE_PX = 1000;                          // a chart this wide has room for "Past 12 months" under every bead
const STEP_MIN_PX = 11.5;                      // a step this tall holds its label
const LIGHT = '#8292A3';                       // the line between the longer periods
const RANGE = { gap: 6, cap: 3 };              // px: from a bead to the bar of its county range, half its end caps

// What the title says of the air: by the turn from the past 4 weeks to the past week (rows), and by the past week's
// class on the map, high, near normal or low (columns). Short, because the longest county names follow "Air over".
const SAID = {
  up: ['is getting thirstier', 'is thirstier lately', 'is thirstier but still low'],
  steady: ['has stayed thirsty', 'is as thirsty as usual', 'is less thirsty than usual'],
  down: ['is thirsty but easing', 'is less thirsty lately', 'is getting less thirsty'],
};

// Every class is one step of the scale, so the narrow top classes (the top 2% of years) are as easy to see as the wide
// middle one. A value sits inside its step in proportion to its percentile.
const stepOf = (pct) => Math.min(STEPS.length - 1, LIMITS.filter((limit) => pct >= limit).length - 1);
const heightOf = (pct) => {
  const k = stepOf(pct);
  return k + (pct - LIMITS[k]) / (LIMITS[k + 1] - LIMITS[k]);
};
// "Thirstier than 98 of 100 years"; in the lowest class the other way round, "Less thirsty than 93 of 100 years", as the
// cards say it.
const isLow = (pct) => pct < LIMITS[1];
const yearsAbove = (pct) => `${Math.floor(pct)} of 100 years`;
const yearsBelow = (pct) => `${Math.floor(100 - pct)} of 100 years`;
const compared = (pct) => (isLow(pct) ? `Less thirsty than ${yearsBelow(pct)}` : `Thirstier than ${yearsAbove(pct)}`);

// period: "past week", or "week to Dec 10" when the ladder is older than the map.
function titleOf(who, { pct, turn }, period) {
  const week = pct[pct.length - 1];
  const level = week >= HIGH ? 0 : isLow(week) ? 2 : 1;
  return `Air over ${who} ${SAID[turn][level]}: ${period} ${
    isLow(week) ? `below ${yearsBelow(week)}` : `topped ${yearsAbove(week)}`}`;
}

// A bar beside each bead from the lowest county to the highest. (Behind the bead it would be hidden in a low chart.)
function countyRange(ranges, radius) {
  return {
    id: 'eddiCountyRange',
    afterDatasetsDraw(c) {
      const { x, y } = c.scales;
      const { ctx } = c;
      ctx.save();
      ctx.strokeStyle = INK2;
      ctx.lineWidth = 2;
      ranges.forEach(([low, high], i) => {
        const at = Math.round(x.getPixelForValue(i) + radius + RANGE.gap);
        const [from, to] = [low, high].map((pct) => y.getPixelForValue(heightOf(pct)));
        ctx.beginPath();
        ctx.moveTo(at, from);
        ctx.lineTo(at, to);
        [from, to].forEach((end) => {
          ctx.moveTo(at - RANGE.cap, end);
          ctx.lineTo(at + RANGE.cap, end);
        });
        ctx.stroke();
      });
      ctx.restore();
    },
  };
}

// The number inside each bead and, where the lengths of time are written without it (past), one "Past" before them all.
function beadNumbers(pct, size, past) {
  return {
    id: 'eddiBeadNumbers',
    afterDatasetsDraw(c) {
      const { ctx } = c;
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = `700 ${size}px ${FONT_FAMILY}`;
      c.getDatasetMeta(0).data.forEach((bead, i) => {
        ctx.fillStyle = textOn(c.data.datasets[0].pointBackgroundColor[i]);
        ctx.fillText(String(Math.floor(pct[i])), bead.x, bead.y + 0.5);
      });
      if (past) {
        ctx.font = `${AXIS_FONT.size}px ${FONT_FAMILY}`;
        ctx.fillStyle = INK2;
        ctx.textAlign = 'right';
        ctx.fillText('Past', c.chartArea.left - 6, c.scales.x.top + 6 + AXIS_FONT.size / 2);
      }
      ctx.restore();
    },
  };
}

export function build(place, [eddi]) {
  const own = eddi && eddi.places[place.fips];
  if (!own) {
    return {
      title: `${place.name}: evaporative demand, past year to past week`,
      empty: 'Evaporative demand is not available for this place today.',
    };
  }
  const { windows, places } = eddi;
  const { pct } = own;
  const colors = [...place.meta.view_classes.eddi].reverse().map(([color]) => color);   // lowest class first
  const counties = Object.keys(places).filter((fips) => fips !== STATEWIDE).map((fips) => places[fips].pct);
  const ranges = windows.map((w, i) => [Math.min(...counties.map((c) => c[i])), Math.max(...counties.map((c) => c[i]))]);
  const state = places[STATEWIDE].pct;
  const names = windows.map((w) => `Past ${w}`);
  const short = windows.map((w) => (w === 'week' ? '1 wk' : w.replace(' months', ' mo').replace(' weeks', ' wk')));
  const wide = place.width >= WIDE_PX;
  const end = shortDay(eddi.date);
  const mapped = eddi.date === eddi.map_date;    // the two downloads can end on different days
  const labels = place.phone ? short
    : (wide ? names : windows).map((name, i) => (mapped && windows[i] === MAP_WINDOW ? `${name} (map)` : name));
  const steps = place.phone ? STEPS_SHORT : STEPS;
  const recent = pct.length - RECENT;
  const radius = place.phone ? 9 : place.height < 110 ? 11 : 13;
  return {
    title: titleOf(place.name, own, mapped ? 'past week' : `week to ${end}`),
    note: `All periods end ${end}. Number: years in 100 that were less thirsty`,
    key: [place.statewide ? { color: INK2, text: 'Lowest to highest county', mark: 'line' }
      : { color: INK2, text: 'Missouri average', mark: 'dash' },
    // A phone has no room for the note, so its date goes here, with no color of its own.
    ...(place.phone ? [{ color: 'transparent', text: `All periods end ${end}`, mark: 'dash' }] : [])],
    summary: `How thirsty the air was for the time of year, over eight periods that all end ${end}. ${
      names.map((name, i) => `${name}: ${compared(pct[i]).toLowerCase()}`).join('. ')}.`,
    table: {
      columns: ['length of time', 'percentile for the time of year', 'Missouri average', 'lowest county', 'highest county'],
      rows: names.map((name, i) => [name, pct[i], state[i], ...ranges[i]]),
    },
    config: chartConfig({
      type: 'line',
      labels,
      datasets: [{
        data: pct.map(heightOf),
        segment: {
          borderColor: ({ p0DataIndex }) => (p0DataIndex >= recent ? INK : LIGHT),
          borderWidth: ({ p0DataIndex }) => (p0DataIndex >= recent ? 4 : 1),
        },
        clip: false,
        pointRadius: radius,
        pointHoverRadius: radius,
        pointBorderColor: INK,
        pointBorderWidth: 1.5,
        pointBackgroundColor: pct.map((p) => colors[stepOf(p)]),
        pointHoverBackgroundColor: pct.map((p) => colors[stepOf(p)]),
      }, ...(place.statewide ? [] : [{
        data: state.map(heightOf),
        borderColor: INK2,
        borderWidth: 1.5,
        borderDash: [4, 4],
        pointRadius: 0,
        pointHoverRadius: 0,
      }])],
      x: { offset: true },
      y: {
        min: 0,
        max: STEPS.length,
        grid: { display: false },
        ticks: {
          stepSize: 0.5,
          // A label in the middle of each step; every second one in a low window, where the steps are thinner than text.
          callback(v) {
            const k = Math.floor(v);
            return v % 1 && (k % 2 || this.height >= STEPS.length * STEP_MIN_PX) ? steps[k] : '';
          },
        },
      },
      tooltip: {
        filter: (item) => item.datasetIndex === 0,
        callbacks: {
          title: ([item]) => (item ? `${names[item.dataIndex]}, to ${end}` : ''),
          label: ({ dataIndex: i }) => [compared(pct[i]),
            place.statewide ? `Counties: from ${Math.floor(ranges[i][0])} to ${Math.floor(ranges[i][1])}`
              : `Missouri average: ${Math.floor(state[i])}`],
        },
      },
      plugins: [bands(colors.map((color, k) => ({ from: k, to: k + 1, color: `${color}40` }))),
        ...(place.statewide ? [countyRange(ranges, radius)] : []), beadNumbers(pct, radius, !wide)],
    }),
  };
}
