// Evaporative demand: is the air's thirst speeding up? A ladder of the same index over eight lengths of time that all
// end on the same day, from the past 12 months at the left to the past week at the right. Each bead holds the number of
// years in 100 that were less thirsty at this time of year, in the map's own class color, and stands on that class's
// step. A line that climbs to the right means the air is drying things faster than before, which is how a fast-forming
// (flash) drought begins; one that falls means it is easing.
// Behind the beads: statewide, the range from the lowest county to the highest; for a county, the Missouri average.
// Values: pipeline/features/g_soil.py (dock/eddi.json), NOAA's index for each length of time; the map is the 2-week one.
import { chartConfig, bands, textOn, INK, INK2, AXIS_FONT, FONT_FAMILY } from './tools.js';

export const files = ['dock/eddi.json'];

const STATEWIDE = '29000';
const LIMITS = [0, 20, 80, 90, 95, 98, 100];   // percentiles where the map's classes begin, lowest class first
const STEPS = ['Low', 'Near normal', 'Top 20%', 'Top 10%', 'Top 5%', 'Top 2% of years'];
const STEPS_SHORT = ['Low', 'Normal', 'Top 20%', 'Top 10%', 'Top 5%', 'Top 2%'];
const HIGH = 80;                               // where the map's "high" classes begin
const MAP_WINDOW = '2 weeks';                  // the length of time the map shows
const RECENT = 3;                              // the last beads (past 4 weeks, 2 weeks, week) the title speaks of
const WIDE_PX = 1000;                          // a chart this wide has room for "Past 12 months" under every bead
const STEP_MIN_PX = 11.5;                      // a step this tall holds its label
const RANGE_COLOR = '#A9B4C0';

// Every class is one step of the scale, so the narrow top classes (the top 2% of years) are as easy to see as the wide
// middle one. A value sits inside its step in proportion to its percentile.
const stepOf = (pct) => Math.min(STEPS.length - 1, LIMITS.filter((limit) => pct >= limit).length - 1);
const heightOf = (pct) => {
  const k = stepOf(pct);
  return k + (pct - LIMITS[k]) / (LIMITS[k + 1] - LIMITS[k]);
};
const years = (pct) => `${Math.floor(pct)} of 100 years`;

function titleOf(who, { pct, turn }) {
  const week = pct[pct.length - 1];
  const high = week >= HIGH;
  const said = {
    up: high ? 'is getting thirstier' : 'is thirstier lately but near normal',
    down: high ? 'is easing but still thirsty' : 'is less thirsty lately',
    steady: high ? 'has stayed thirsty' : 'is about as thirsty as usual',
  }[turn];
  return `Air over ${who} ${said}: past week ${week < LIMITS[1] ? `lower than ${years(100 - week)}` : `topped ${years(week)}`}`;
}

// A soft bar behind each bead from the lowest county to the highest.
function countyRange(ranges) {
  return {
    id: 'eddiCountyRange',
    beforeDatasetsDraw(c) {
      const { x, y } = c.scales;
      const { ctx } = c;
      ctx.save();
      ctx.strokeStyle = RANGE_COLOR;
      ctx.lineWidth = 5;
      ctx.lineCap = 'round';
      ranges.forEach(([low, high], i) => {
        ctx.beginPath();
        ctx.moveTo(x.getPixelForValue(i), y.getPixelForValue(heightOf(low)));
        ctx.lineTo(x.getPixelForValue(i), y.getPixelForValue(heightOf(high)));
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
  const labels = place.phone ? short
    : (wide ? names : windows).map((name, i) => (windows[i] === MAP_WINDOW ? `${name} (map)` : name));
  const steps = place.phone ? STEPS_SHORT : STEPS;
  const recent = pct.length - RECENT;
  const radius = place.phone ? 9 : place.height < 110 ? 11 : 13;
  return {
    title: titleOf(place.name, own),
    note: 'Each number: years in 100 that were less thirsty for the season',
    key: place.statewide ? [{ color: RANGE_COLOR, text: 'Lowest to highest county', mark: 'band' }]
      : [{ color: INK2, text: 'Missouri average', mark: 'dash' }],
    summary: `How thirsty the air was for the time of year, over eight lengths of time that end on the same day. ${
      names.map((name, i) => `${name}: above ${years(pct[i])}`).join('. ')}.`,
    table: {
      columns: ['length of time', 'percentile for the time of year', 'Missouri average', 'lowest county', 'highest county'],
      rows: names.map((name, i) => [name, pct[i], state[i], ...ranges[i]]),
    },
    config: chartConfig({
      type: 'line',
      labels,
      datasets: [{
        data: pct.map(heightOf),
        borderColor: INK,
        borderWidth: 1.5,
        segment: { borderWidth: ({ p0DataIndex }) => (p0DataIndex >= recent ? 4 : 1.5) },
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
          title: ([item]) => (item ? names[item.dataIndex] : ''),
          label: ({ dataIndex: i }) => [`The air was thirstier than in ${years(pct[i])}`,
            place.statewide ? `Counties: from ${Math.floor(ranges[i][0])} to ${Math.floor(ranges[i][1])}`
              : `Missouri average: ${Math.floor(state[i])}`],
        },
      },
      plugins: [bands(colors.map((color, k) => ({ from: k, to: k + 1, color: `${color}40` }))),
        ...(place.statewide ? [countyRange(ranges)] : []), beadNumbers(pct, radius, !wide)],
    }),
  };
}
