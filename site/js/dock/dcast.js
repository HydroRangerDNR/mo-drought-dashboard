// Drought forecast (USGS River DroughtCast): when does low flow come, where, and when does it go?
//
// Missouri, and a county without a forecast streamgage: one dot per streamgage for each of the 13 weeks, in the three
// parts of the state, colored by its forecast. A streamgage keeps its spot from week to week (the longest in drought
// first), so the eye can follow it: a solid block stays dry, a ragged edge comes and goes. Tried and dropped: each
// week sorted worst first (reads as plain bars, and no river can be followed) and 13 small maps of Missouri (too
// small on a laptop or phone). A county with one: its forecast range, week by week, as its pop-up card draws it
// (js/features/droughtcast.js), at the dock's full width.
//
// The observed week comes first, set apart. The box around a week is the week the map shows; dragging it moves the map
// (chart-scrub.js, which takes the weeks from the first dataset). The title and the order of the streamgages come from
// dock/dcast.json, the forecasts from dcast/sites.json, the file of the map's own slider and pop-up cards. A forecast
// is shown as a category and its range, never as a percentile number (DECISIONS.md).
import { chartConfig, bands, FONT_FAMILY, INK, INK2, NAVY, GRID, AXIS } from './tools.js';
import { BANDS, bandPlace } from '../features/droughtcast.js';
import { scrubHandle } from '../chart-scrub.js';

export const files = ['dock/dcast.json', 'dcast/sites.json'];

const DRY = ['extreme', 'severe', 'moderate'];   // USGS's streamflow drought categories, driest first
const OBSERVED_AT = -0.25;       // x of the observed week; the forecast weeks are at 1 to 13
const FIRST_X = -0.85;
const AFTER_LAST = 0.6;
const PHONE_WEEKS = [4, 8, 13];  // the weeks whose dates fit on a phone
const TOP = 16;                  // px above the plot, for the handle's grip
const COUNT_ROOM = 17;           // px of the plot kept for the counts above the dots
const LANE_GAP = 6;              // px between the parts of the state

const isDry = (cls) => DRY.includes(cls);
const fontOf = (size, weight = 400) => `${weight} ${size}px ${FONT_FAMILY}`;

export function build(place, [layout, forecast]) {
  const own = layout && layout.places && layout.places[place.fips];
  if (!own || !forecast || !forecast.weeks.length) {
    return { title: 'USGS streamflow drought forecast', empty: 'The forecast is not available today. See Sources.' };
  }
  return own.site ? countyChart(place, own, layout, forecast) : stateChart(place, own, layout, forecast);
}

// The x axis both charts share: the observed day, then the 13 forecast weeks.
function weekScale(place, layout, forecast) {
  const count = forecast.weeks.length;
  return {
    type: 'linear',
    min: FIRST_X,
    max: count + AFTER_LAST,
    afterBuildTicks: (scale) => {
      scale.ticks = [OBSERVED_AT, ...forecast.weeks.map((w) => w.week)]
        .filter((x) => !place.phone || x === OBSERVED_AT || PHONE_WEEKS.includes(x)).map((value) => ({ value }));
    },
    ticks: {
      padding: 4,
      callback: (x) => (x === OBSERVED_AT ? `${place.phone ? '' : 'Observed '}${layout.observed.day}` : forecast.weeks[x - 1].day),
    },
  };
}

// The handle's weeks: one point per forecast week, never drawn.
function weekPoints(forecast) {
  return { data: forecast.weeks.map((w) => ({ x: w.week, y: null })) };
}

// A dashed line between what was observed and what is forecast.
const forecastStarts = {
  id: 'forecastStarts',
  beforeDatasetsDraw(c) {
    const { ctx, chartArea: { top, bottom } } = c;
    const x = Math.round(c.scales.x.getPixelForValue((OBSERVED_AT + 1) / 2)) + 0.5;
    ctx.save();
    ctx.strokeStyle = AXIS;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x, top);
    ctx.lineTo(x, bottom);
    ctx.stroke();
    ctx.restore();
  },
};

// ------------------------------------------------------------------ one dot per streamgage
// Where the dots of one week go, in px from the week's middle and from the bottom of the plot: rows of `across` dots
// in each part of the state, as large as the week's width and the room above the axis allow.
function dotField(regions, width, height) {
  const room = Math.max(1, height - LANE_GAP * (regions.length - 1));
  let across = 1;
  let step = 0;
  for (let n = 3; n <= 20; n += 1) {
    const rows = regions.reduce((sum, r) => sum + Math.ceil(r.sites.length / n), 0);
    const fits = Math.min(width / n, room / rows);
    if (fits > step) {
      [across, step] = [n, fits];
    }
  }
  const spots = new Map();   // site_no -> [x, y]
  const lanes = [];          // { region, from, to } in px, bottom to top
  let from = 0;
  [...regions].reverse().forEach((region) => {
    region.sites.forEach((site, i) => {
      spots.set(site, [((i % across) - (across - 1) / 2) * step, from + (Math.floor(i / across) + 0.5) * step]);
    });
    const to = from + Math.ceil(region.sites.length / across) * step;
    lanes.push({ region, from, to });
    from = to + LANE_GAP;
  });
  return { spots, lanes, step };
}

function stateChart(place, own, layout, forecast) {
  const { classes, sites, weeks } = forecast;
  const order = layout.regions.flatMap((r) => r.sites);

  // columns[0] is the observed day, columns[1] to [13] the forecast weeks: each streamgage's category (null: no value).
  const columns = [order.map((id) => sites[id].observed_cls), ...weeks.map((w, i) => order.map((id) => sites[id].cls[i]))];
  const dots = columns.flatMap((list, w) => list.map((cls, i) => ({ x: w, y: 0, w, id: order[i], cls })));
  // The dots get their places once Chart.js knows the plot's size: on a phone that depends on the lines of the title
  // and the key above it, and a size measured earlier is wrong. (y runs from 0 to 1 over the plot.)
  let field = { step: 1, lanes: [] };   // until then
  const placeDots = {
    id: 'placeDots',
    afterLayout({ chartArea: { width, height } }) {
      const weekWidth = width / (weeks.length + AFTER_LAST - FIRST_X);
      field = dotField(layout.regions, weekWidth * 0.86, height - COUNT_ROOM);
      dots.forEach((dot) => {
        const [x, y] = field.spots.get(dot.id);
        dot.x = (dot.w || OBSERVED_AT) + x / weekWidth;
        dot.y = y / height;
      });
    },
  };
  const dotRadius = () => field.step / 2 - (field.step > 6 ? 0.8 : 0.3);
  const dry = columns.map((list) => list.filter(isDry).length);
  const known = columns.map((list) => list.filter(Boolean).length);
  const most = Math.max(...dry.slice(1));
  const dayOf = (w) => (w ? weeks[w - 1].label : `Observed ${layout.observed.day}`);
  const unread = !place.phone && columns.some((list) => list.includes(null));   // on a phone the tooltip counts them

  // One week in words, for the tooltip on a phone, where a dot is too small to point at.
  const weekLines = (w) => [
    `${dry[w]} of ${known[w]} streamgages in drought`,
    ...DRY.map((cls) => [columns[w].filter((c) => c === cls).length, classes[cls].short]).filter(([n]) => n)
      .map(([n, name]) => `${name}: ${n}`),
    known[w] < order.length ? `No reading: ${order.length - known[w]}` : '',
  ];

  return {
    title: own.title,
    note: place.statewide ? 'One dot per gage, same spot each week' : 'One dot per gage',   // a county's title is longer
    key: [...DRY, 'none'].map((cls) => ({ color: classes[cls].color, text: classes[cls].short, mark: 'dot' }))
      .concat(unread ? [{ color: forecast.missing_color, text: 'No reading', mark: 'dot' }] : []),
    summary: `One dot for each of ${order.length} streamgages, in ${weeks.length} forecast weeks. In streamflow drought: ${dry[0]} of `
      + `${known[0]} observed ${layout.observed.day}; forecast ${weeks.map((w, i) => `${dry[i + 1]} on ${w.day}`).join(', ')}.`,
    table: {
      columns: ['streamgage', 'site number', 'part of Missouri', `observed ${layout.observed.date}`, ...weeks.map((w) => `forecast ${w.date}`)],
      rows: order.map((id, i) => [sites[id].name, id, layout.regions.find((r) => r.sites.includes(id)).label,
        ...columns.map((list) => (list[i] ? classes[list[i]].short : 'No value'))]),
    },
    ...(place.phone ? {} : { placeOf: ({ datasetIndex, index }) => (datasetIndex === 1 ? { point: dots[index].id } : null) }),
    // The chart follows the pointer on the map, but rings its dots itself (ringDots): the shared ring (render.js) is made
    // for larger dots and would cover the neighbors of these.
    elementsOf: () => [],
    config: chartConfig({
      type: 'scatter',
      datasets: [weekPoints(forecast), {
        data: dots,
        backgroundColor: dots.map((d) => (d.cls ? classes[d.cls].color : forecast.missing_color)),
        borderColor: dots.map((d) => (isDry(d.cls) ? 'rgba(20, 38, 61, 0.35)' : '#9AA6B2')),
        parsing: false,   // the dots are placed after Chart.js has read them (placeDots)
        borderWidth: () => (field.step > 6 ? 0.8 : 0.5),
        radius: dotRadius,
        hoverRadius: dotRadius,   // ringDots marks the dot pointed at
        hitRadius: () => field.step / 2,
      }],
      padding: { top: TOP, left: place.phone ? 50 : 56 },
      interaction: place.phone ? { mode: 'nearest', axis: 'x', intersect: false } : { mode: 'nearest', intersect: true },
      x: weekScale(place, layout, forecast),
      y: { display: false, min: 0, max: 1 },
      tooltip: {
        filter: (item, i) => i === 0,
        callbacks: {
          title: ([item]) => (item ? (place.phone ? dayOf(item.raw.w) : sites[item.raw.id].name) : ''),
          label: ({ raw }) => (place.phone ? weekLines(raw.w)
            : raw.w ? sites[raw.id].week_lines[raw.w - 1].slice(0, 2) : sites[raw.id].observed_line),
        },
      },
      plugins: [placeDots, laneMarks(() => field.lanes, own.region, place), forecastStarts, weekCounts(dry, most, place),
        ringDots(dots, sites, place), scrubHandle],
    }),
  };
}

// The names of the parts of the state, a thin line between them, and a tint behind the part the county is in.
function laneMarks(lanesNow, ownRegion, place) {
  return {
    id: 'lanes',
    beforeDatasetsDraw(c) {
      const { ctx, chartArea: { left, right, bottom } } = c;
      const y = (px) => bottom - px;
      ctx.save();
      ctx.textBaseline = 'middle';
      lanesNow().forEach(({ region, from, to }, i) => {
        const mine = region.key === ownRegion;
        if (mine) {
          ctx.fillStyle = '#E4ECF6';
          ctx.fillRect(0, y(to) - LANE_GAP / 2, right, y(from) - y(to) + LANE_GAP);
        }
        ctx.font = fontOf(place.phone ? 10.5 : 11.5, mine ? 700 : 500);
        ctx.fillStyle = mine ? NAVY : INK2;
        ctx.fillText(region.label, 4, (y(from) + y(to)) / 2);
        if (i) {
          ctx.fillStyle = GRID;
          ctx.fillRect(left, Math.round(y(from) + LANE_GAP / 2), right - left, 1);
        }
      });
      ctx.restore();
    },
  };
}

// The number in drought above each week, the highest one heavier.
function weekCounts(dry, most, place) {
  return {
    id: 'weekCounts',
    afterDatasetsDraw(c) {
      const { ctx, chartArea: { top } } = c;
      ctx.save();
      ctx.textBaseline = 'top';
      if (place.phone) {
        ctx.font = fontOf(10, 500);
        ctx.fillStyle = INK2;
        ctx.fillText('In drought', 4, top + 2);
      }
      ctx.textAlign = 'center';
      dry.forEach((n, w) => {
        const peak = w > 0 && n === most && n > 0;
        ctx.font = fontOf(place.phone ? 10 : 11, peak ? 700 : 500);
        ctx.fillStyle = peak ? INK : INK2;
        ctx.fillText(place.phone ? String(n) : `${n} in drought`, c.scales.x.getPixelForValue(w || OBSERVED_AT), top + 2);
      });
      ctx.restore();
    },
  };
}

// Rings the streamgage pointed at, here or on the map (or a county's streamgages), in every week, so its winter can be
// followed. On a phone a tap here is about the whole week, so only the map's place is ringed.
function ringDots(dots, sites, place) {
  return {
    id: 'ringDots',
    afterDatasetsDraw(c) {
      const [active] = place.phone ? [] : c.getActiveElements();
      const { point, fips } = active ? { point: dots[active.index].id } : c.$mapPlace || {};
      if (!point && !fips) {
        return;
      }
      const { ctx } = c;
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2;
      c.getDatasetMeta(1).data.forEach((dot, i) => {
        if (dots[i].id === point || sites[dots[i].id].fips === fips) {
          ctx.beginPath();
          ctx.arc(dot.x, dot.y, dot.options.radius + 1.5, 0, 2 * Math.PI);
          ctx.stroke();
        }
      });
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ one streamgage's forecast range
const classAt = (percentile) => BANDS[Math.min(BANDS.length - 1, Math.floor(bandPlace(percentile)))][2];

function countyChart(place, own, layout, forecast) {
  const site = forecast.sites[own.site];
  const { classes, weeks } = forecast;
  const short = (cls) => (cls ? classes[cls].short : 'No value');
  const has = (i) => site.lo[i] !== null && site.hi[i] !== null;
  const middle = (cls) => BANDS.findIndex(([, , key]) => key === cls) + 0.5;
  // The observed value is known only as a category (USGS's file gives no finer number), so its dot is mid-band.
  const dots = [{ x: OBSERVED_AT, y: site.observed_cls ? middle(site.observed_cls) : null, w: 0, cls: site.observed_cls },
    ...weeks.map((w, i) => ({ x: w.week, y: site.pd[i] === null ? null : bandPlace(site.pd[i]), w: w.week, cls: site.cls[i] }))];
  const range = (i) => (has(i) ? [short(classAt(site.lo[i])), short(classAt(site.hi[i]))] : ['No value', 'No value']);
  const weekWords = (i) => [
    `Most likely: ${short(site.cls[i]).toLowerCase()}`,
    has(i) ? `90% range: ${[...new Set(range(i))].join(' to ').toLowerCase()}` : '',
    site.week_lines[i].find((line) => line.startsWith('Most likely flow')),
  ];
  return {
    title: own.title,
    note: 'Bar: the USGS is 90% sure flow will land in it',
    key: [{ color: INK, text: 'Most likely', mark: 'dot' }, { color: classes.moderate.color, text: '90% range', mark: 'band' }],
    summary: `${site.name}. ${site.observed_line}. Most likely category by week: `
      + `${weeks.map((w, i) => `${w.day} ${short(site.cls[i]).toLowerCase()}`).join(', ')}.`,
    table: {
      columns: ['date', 'kind', 'most likely', 'driest in the 90% range', 'wettest in the 90% range'],
      rows: [[layout.observed.date, 'observed', short(site.observed_cls), '', ''],
        ...weeks.map((w, i) => [w.date, 'forecast', short(site.cls[i]), ...range(i)])],
    },
    elementsOf: ({ point }) => (point === own.site ? dots.map((dot, index) => ({ datasetIndex: 1, index })) : []),
    config: chartConfig({
      type: 'scatter',
      datasets: [weekPoints(forecast), {
        data: dots,
        backgroundColor: INK,
        borderColor: '#FFFFFF',
        borderWidth: 1.5,
        radius: place.phone ? 4 : 5.5,
        hoverRadius: place.phone ? 5 : 7,
        hoverBackgroundColor: INK,
        hoverBorderColor: '#FFFFFF',
        clip: 8,   // a dot at the very top stays whole
      }],
      padding: { top: TOP },
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      x: weekScale(place, layout, forecast),
      y: {
        min: 0,
        max: BANDS.length,
        grid: { display: false },
        afterBuildTicks: (scale) => {
          scale.ticks = BANDS.map((band, i) => ({ value: i + 0.5 }));
        },
        ticks: { callback: (value) => classes[BANDS[Math.floor(value)][2]].short },
      },
      tooltip: {
        filter: (item, i) => i === 0,
        callbacks: {
          title: ([item]) => (item ? (item.raw.w ? weeks[item.raw.w - 1].label : `Observed ${layout.observed.day}`) : ''),
          label: ({ raw }) => (raw.w ? weekWords(raw.w - 1) : short(raw.cls)),
        },
      },
      plugins: [
        bands(BANDS.map(([, , cls], i) => ({ from: i, to: i + 1, color: `${classes[cls].color}${cls === 'none' ? '30' : '2E'}` }))),
        forecastStarts, rangeBars(site, classes, place), scrubHandle],
    }),
  };
}

// Each week's 90% range as an upright bar, in the color of every category it passes through.
function rangeBars(site, classes, place) {
  return {
    id: 'rangeBars',
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const half = place.phone ? 4 : 8;
      ctx.save();
      site.lo.forEach((lo, i) => {
        if (lo === null || site.hi[i] === null) {
          return;
        }
        const x = c.scales.x.getPixelForValue(i + 1);
        const [from, to] = [bandPlace(lo), bandPlace(site.hi[i])];
        BANDS.forEach(([, , cls], band) => {
          const a = Math.max(from, band);
          const b = Math.min(to, band + 1);
          if (b > a) {
            ctx.fillStyle = classes[cls].color;
            ctx.fillRect(x - half, c.scales.y.getPixelForValue(b), 2 * half, c.scales.y.getPixelForValue(a) - c.scales.y.getPixelForValue(b));
          }
        });
        ctx.strokeStyle = 'rgba(20, 38, 61, 0.45)';
        ctx.lineWidth = 1;
        ctx.strokeRect(x - half, c.scales.y.getPixelForValue(to), 2 * half, c.scales.y.getPixelForValue(from) - c.scales.y.getPixelForValue(to));
      });
      ctx.restore();
    },
  };
}
