// Plan indices: which index pushes the phase, and what is this dashboard's judgment? The five phases of the 2023 state
// drought plan are lanes, Phase 0 on the left to Phase 4 on the right, in the map's colors.
// A county: each primary index is a chip in the lane of the phase it points to, in order from the lowest phase to the
// highest, so the chips step down like a stair and the middle one, which sets the county's color, is in the middle.
// Missouri: one row per index, the share of the counties it puts in each phase, from the index that points highest to
// the one that points lowest, with the map's own row (the middle of each county's indices) ringed where it falls. The
// title says where the indices point, not what they cause: an index far above the others is outvoted by the middle.
// Values: dock/plan.json (pipeline/features/g_plan.py), which holds every phase and count; no trigger value is applied
// here.
import { chartConfig, plural, INK, INK2, NAVY, FONT_FAMILY } from './tools.js';

export const files = ['dock/plan.json'];

const EDGE = 'rgba(20, 30, 40, 0.35)';
const NO_VALUE = '#C9D1D8';
const GAP = 6;                // px between a chip and the words beside it
const MIN_PART = 5;           // px, the narrowest part of a bar that gets an edge line

export function build(place, [plan]) {
  if (!plan) {
    return { title: `${place.name}: drought plan indices`, empty: 'The plan indices could not be loaded.' };
  }
  return place.statewide ? statewide(place, plan) : county(place, plan);
}

const phaseName = (plan, phase) => `Phase ${phase} (${plan.phases[phase].name})`;

// A color mixed with white: share 1 is the color itself.
function tint(hex, share) {
  const n = parseInt(hex.slice(1), 16);
  const mixed = [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(255 + (v - 255) * share));
  return `rgb(${mixed.join(', ')})`;
}

const capital = (text) => text[0].toUpperCase() + text.slice(1);

function font(size, weight = 400) {
  return `${weight} ${size}px ${FONT_FAMILY}`;
}

// Centered words on a phase's color. Printed in black and white the two dark phases would hide their black words, so on
// paper every word gets a white ground.
function wordsOnColor(ctx, text, x, y, color, print) {
  if (print) {
    const width = ctx.measureText(text).width + 6;
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(x - width / 2, y - 7, width, 14);
  }
  ctx.fillStyle = color;
  ctx.textAlign = 'center';
  ctx.fillText(text, x, y);
}

// ------------------------------------------------------------------ one county

// The county's indices with a value from the lowest phase to the highest (ties in the plan's order), and which of them
// is the middle one: with an even number the lower of the two (middle_phase() in pipeline/features/f_scorecard.py).
// split: two different phases are in the middle, so which one is used matters and the words say so.
function lineUp(plan, fips) {
  const rows = plan.indices.map((index, order) => ({ ...index, order, ...plan.counties[fips][order] }));
  const lined = rows.filter((r) => r.phase !== null).sort((a, b) => a.phase - b.phase || a.order - b.order);
  const middle = Math.floor((lined.length - 1) / 2);
  const other = lined.length % 2 ? null : lined[middle + 1];
  return { rows, lined, middle, split: Boolean(other) && other.phase !== lined[middle].phase };
}

function countyTitle(place, lined, middle, split) {
  const low = lined[0].phase;
  const high = lined[lined.length - 1].phase;
  if (lined.length === 1) {
    return `${place.name}: the only index with a value points to Phase ${low}`;
  }
  if (low === high) {
    return `${place.name}: ${lined.length === 2 ? 'both' : `all ${lined.length}`} indices point to Phase ${low}`;
  }
  if (split) {
    const two = lined.length === 2 ? 'its two indices' : 'the middle two';
    return `${place.name}: ${two} point to Phases ${lined[middle].phase} and ${lined[middle + 1].phase}; the map uses ${lined[middle].phase}`;
  }
  return `${place.name}: indices span Phases ${low} to ${high}; the middle one is Phase ${lined[middle].phase}`;
}

function county(place, plan) {
  const { rows, lined, middle, split } = lineUp(plan, place.fips);
  if (!lined.length) {
    return { title: `${place.name}: drought plan indices`, empty: 'No primary index has a value for this county yet.' };
  }
  const skipped = rows.filter((r) => r.phase === null);
  const chosen = lined[middle];
  return {
    title: countyTitle(place, lined, middle, split),
    note: 'Below 0 is drier. Taking the middle is this dashboard\'s choice, not the plan\'s.',
    summary: `${lined.map((r) => `${r.name} ${r.value}: ${phaseName(plan, r.phase)}`).join('. ')}. `
      + `${split ? 'The lower of the two middle ones' : 'The middle one'}, ${chosen.name}, sets the map color.`
      + (skipped.length ? ` Skipped: ${skipped.map((r) => `${r.name}, ${r.why}`).join('; ')}.` : ''),
    table: {
      columns: ['index', 'value', 'period', 'phase', 'sets the map color'],
      rows: rows.map((r) => (r.phase === null ? [r.name, '', r.why, '', '']
        : [r.name, r.value, r.when, r.phase, r === chosen ? 'yes' : ''])),
    },
    config: chartConfig({
      type: 'scatter',
      datasets: [{ data: lined.map((r, i) => ({ x: r.phase + 0.5, y: i })), pointRadius: 0, pointHoverRadius: 0 }],
      x: { min: 0, max: plan.phases.length, display: false },
      y: { min: -0.5, max: lined.length - 0.5, reverse: true, display: false },
      padding: place.phone ? { top: 16, right: 1, bottom: skipped.length ? 19 : 1, left: 0 }
        : { top: 22, right: skipped.length ? 212 : 1, bottom: 2, left: 0 },
      interaction: { mode: 'nearest', axis: 'y', intersect: false },   // a row is one index, wherever it is pointed at
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? lined[items[0].dataIndex].name : ''),
          label: (item) => {
            const r = lined[item.dataIndex];
            return [r.measures, `${r.value}${r.words ? `, ${r.words}` : ''} (${r.when.replace(/^To /, 'to ')})`,
              `${phaseName(plan, r.phase)} in the plan: ${r.triggers[r.phase]}`,
              r === chosen ? `The ${split ? 'lower of the two middle ones' : 'middle one'}: it sets the map color` : ''];
          },
        },
      },
      plugins: [lanes(plan, chosen.phase, place), chips(lined, middle, split, place), skippedList(skipped, place)],
    }),
  };
}

// The five lanes: a heading in the phase's color over a lane in a light tint of it, stronger where the middle falls.
function lanes(plan, chosenPhase, place) {
  return {
    id: 'planLanes',
    beforeDatasetsDraw(c) {
      const { left, right, top, bottom } = c.chartArea;
      const width = (right - left) / plan.phases.length;
      const head = place.phone ? 15 : 20;
      const { ctx } = c;
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 1;
      ctx.strokeStyle = EDGE;
      ctx.font = font(place.phone ? 11 : 12, 600);
      const fits = (text) => ctx.measureText(text).width <= width - 8;
      // The plan's name for Phase 0 sounds like a warning; it "represents the lack of drought conditions" (page E-1). Lanes
      // too narrow for the names (a phone, the printed page) have the numbers alone; the legend has both.
      const named = plan.phases.map((phase, i) => `Phase ${i} ${phase.name}`);
      const heads = place.phone || !named.every(fits) ? plan.phases.map((phase, i) => `Phase ${i}`) : named;
      if (heads === named && fits(`${named[0]} (no drought)`)) {
        heads[0] += ' (no drought)';
      }
      plan.phases.forEach((phase, i) => {
        const x = left + i * width;
        ctx.fillStyle = tint(phase.color, i === chosenPhase ? 0.42 : 0.13);
        ctx.fillRect(x, top, width, bottom - top);
        ctx.fillStyle = phase.color;
        ctx.fillRect(x, top - head, width, head);
        ctx.strokeRect(Math.round(x) + 0.5, Math.round(top - head) + 0.5, Math.round(width), Math.round(bottom - top + head) - 1);
        wordsOnColor(ctx, heads[i], x + width / 2, top - head / 2 + 0.5, phase.text, place.print);
      });
      ctx.restore();
    },
  };
}

// The words beside a chip: { near } on the side with more room, { far } on the other. The middle chip's say what it does,
// and with two different phases in the middle the other one's say that it is not used.
// On a phone a chip holds only its value, so the index's name stands beside it too, in the longest wording that fits.
function wordsBeside(lined, i, middle, split, phone, fits) {
  const { short, phase } = lined[i];
  if (i !== middle) {
    if (split && i === middle + 1 && !phone) {
      return { near: 'Higher of the two middle ones: not used' };
    }
    const end = { [lined[0].phase]: 'Lowest', [lined[lined.length - 1].phase]: 'Highest' }[phase];
    return { near: phone ? short : (phase !== lined[middle].phase && end) || '' };
  }
  if (!phone) {
    return { near: lined.length === 1 ? 'Sets the map color' : `${split ? 'Lower of the two middle ones' : 'Middle'}: sets the map color` };
  }
  const which = lined.length === 1 ? '' : split ? 'lower middle, ' : 'middle, ';
  const near = [`${short}: ${which}sets the map color`, `${short}: ${which}sets color`].find(fits);
  return near ? { near } : { near: 'Middle: sets color', far: short };
}

// A chip per index, one to a row.
function chips(lined, middle, split, place) {
  return {
    id: 'planChips',
    afterDatasetsDraw(c) {
      const { left, right } = c.chartArea;
      const { ctx } = c;
      const height = Math.min(place.phone ? 16 : 22, c.scales.y.height / lined.length - 2);
      const size = Math.min(place.phone ? 11 : 12.5, height - 2);   // smaller text on a low screen
      ctx.save();
      ctx.textBaseline = 'middle';
      lined.forEach((r, i) => {
        const y = c.scales.y.getPixelForValue(i);
        const isMiddle = i === middle;
        const name = place.phone ? '' : `${r.short}  `;
        const value = place.phone ? r.value.replace('percentile', 'pct.') : r.value;
        ctx.font = font(size);
        const nameWidth = ctx.measureText(name).width;
        ctx.font = font(size, 700);
        const textWidth = nameWidth + ctx.measureText(value).width;
        const half = textWidth / 2 + (place.phone ? 6 : 10);
        // In the middle of its lane, but never past the ends of the chart, where a narrow phone would cut it.
        const x = Math.min(Math.max(c.scales.x.getPixelForValue(r.phase + 0.5), left + half + 2), right - half - 2);
        ctx.beginPath();
        ctx.roundRect(x - half, y - height / 2, 2 * half, height, height / 2);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.lineWidth = isMiddle ? 2.5 : 1;
        ctx.strokeStyle = isMiddle ? NAVY : EDGE;
        ctx.stroke();
        ctx.fillStyle = INK;
        ctx.textAlign = 'left';
        ctx.fillText(value, x - textWidth / 2 + nameWidth, y + 0.5);
        ctx.font = font(size);
        ctx.fillText(name, x - textWidth / 2, y + 0.5);

        const toRight = right - x >= x - left;
        const room = (toRight ? right - x : x - left) - half - GAP;
        ctx.font = font(size, isMiddle ? 700 : 400);
        ctx.fillStyle = isMiddle ? NAVY : INK;
        ctx.lineWidth = 3;
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.75)';
        const words = wordsBeside(lined, i, middle, split, place.phone, (text) => ctx.measureText(text).width <= room);
        const write = (text, onRight) => {
          ctx.textAlign = onRight ? 'left' : 'right';
          ctx.strokeText(text, onRight ? x + half + GAP : x - half - GAP, y + 0.5);   // a light edge where it crosses a lane's line
          ctx.fillText(text, onRight ? x + half + GAP : x - half - GAP, y + 0.5);
        };
        write(words.near, toRight);
        if (words.far) {
          write(words.far, !toRight);
        }
      });
      ctx.restore();
    },
  };
}

// The indices without a value, beside the lanes (under them on a phone), each with the reason.
function skippedList(skipped, place) {
  return {
    id: 'planSkipped',
    afterDatasetsDraw(c) {
      if (!skipped.length) {
        return;
      }
      const { left, right, top, bottom } = c.chartArea;
      const { ctx } = c;
      ctx.save();
      ctx.textAlign = 'left';
      ctx.fillStyle = INK2;
      if (place.phone) {
        ctx.textBaseline = 'alphabetic';
        ctx.font = font(11);
        const names = `Skipped, no value: ${skipped.map((r) => r.short).join(', ')}`;
        ctx.fillText(ctx.measureText(names).width <= right - left ? names : `Skipped: ${skipped.length} indices with no value`, left, bottom + 16);
      } else {
        ctx.textBaseline = 'middle';
        ctx.font = font(12, 600);
        ctx.fillText('Skipped', right + 14, top - 10);
        const reasons = skipped.length * 36 - 4 <= bottom - top;   // a name and its reason take 36 px, a name alone 16
        skipped.forEach((r, i) => {
          const y = top + 11 + i * (reasons ? 36 : 16);
          ctx.fillStyle = INK;
          ctx.font = font(12, 600);
          ctx.fillText(r.short, right + 14, y);
          if (reasons) {
            ctx.fillStyle = INK2;
            ctx.font = font(12);
            ctx.fillText(capital(r.why), right + 14, y + 15);
          }
        });
      }
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ Missouri

function statewide(place, plan) {
  const state = plan.statewide;
  const total = Object.keys(plan.counties).length;
  const rows = plan.indices.map((index, order) => ({ ...index, order, ...state.indices[order] })).filter((r) => r.missing < total)
    .sort((a, b) => (b.higher - b.lower) - (a.higher - a.lower));
  if (!rows.length) {
    return { title: 'Missouri: drought plan indices', empty: 'No primary index has a value yet.' };
  }
  const absent = plan.indices.filter((index) => !rows.some((r) => r.key === index.key)).map((index) => index.short);
  const map = { short: 'Map color (middle)', name: 'The map: the middle index', measures: 'The middle phase of each county\'s indices', counts: state.rules.middle, missing: state.no_value };
  // The map's row goes where it belongs: under the indices that point higher more often than lower.
  const at = rows.filter((r) => r.higher >= r.lower).length;
  const all = [...rows.slice(0, at), map, ...rows.slice(at)];
  const size = Math.max(10, Math.min(12.5, (place.height - 6) / all.length - 1));   // smaller text on a low screen
  const parts = [...plan.phases.map((phase, i) => ({ text: `Phase ${i}`, full: phaseName(plan, i), color: phase.color, ink: phase.text, of: (r) => r.counts[i] })),
    { text: 'No value', full: 'No value', color: NO_VALUE, ink: INK, of: (r) => r.missing }];
  return {
    title: statewideTitle(rows),
    note: place.phone ? '' : `Each bar: all ${total} counties.${absent.length ? ` No values now: ${absent.join(', ')}` : ''}`,
    // A phone has room for "Phase 0", then only the numbers.
    key: parts.map(({ color, text }, i) => ({ color, text: place.phone && i ? text.replace('Phase ', '') : text })),
    summary: all.map((r) => `${r.name}: ${parts.filter((p) => p.of(r)).map((p) => `${plural(p.of(r), 'county', 'counties')} ${p.full}`).join(', ')}`).join('. ') + '.',
    table: {
      columns: ['index', ...parts.map((p) => `${p.full}, counties`), 'points higher than the map, counties', 'points lower than the map, counties'],
      rows: all.map((r) => [r.name, ...parts.map((p) => p.of(r)), r === map ? '' : r.higher, r === map ? '' : r.lower]),
    },
    config: chartConfig({
      labels: all.map((r) => r.short),
      datasets: parts.map((part) => ({
        label: part.full,
        data: all.map((r) => part.of(r)),
        backgroundColor: part.color,   // no border: on a phone it would cover the one county of a narrow part
        hoverBackgroundColor: part.color,
        hoverBorderColor: NAVY,
        hoverBorderWidth: 2,
        barPercentage: 1,
        categoryPercentage: place.height < 120 ? 0.88 : 0.78,
        stack: 'counties',
      })),
      x: { stacked: true, min: 0, max: total, display: false },
      y: { stacked: true, display: false },
      padding: { top: 3, right: place.phone ? 14 : 236, bottom: 3, left: place.phone ? 110 : 130 },   // room for the words beside the bars
      options: { indexAxis: 'y' },
      interaction: { mode: 'nearest', axis: 'xy', intersect: true },
      tooltip: {
        callbacks: {
          title: (items) => (items.length ? all[items[0].dataIndex].name : ''),
          label: (item) => {
            const r = all[item.dataIndex];
            return [r.measures, `${parts[item.datasetIndex].full}: ${item.raw} of ${total} counties`,
              r === map ? '' : `Higher than the map in ${r.higher ? plural(r.higher, 'county', 'counties') : 'no county'}, lower in ${r.lower || 'none'}`];
          },
        },
      },
      plugins: [barEdges(parts), rowWords(all, map, parts, place.phone ? 11 : size, place), countyMarks(all, map, plan)],
    }),
    elementsOf: () => [],   // the shared outline takes a flat bar's whole row; countyMarks() outlines the county's part of it
  };
}

// rows: from the index that points higher than the map most often to the one that points lower most often.
function statewideTitle(rows) {
  const first = rows[0];
  const last = rows[rows.length - 1];
  if (rows.length === 1) {
    return `Only ${first.label} has values today`;
  }
  const up = first.higher > first.lower;
  const down = last.lower > last.higher;
  if (up && down) {
    return `${capital(first.label)} points highest; ${last.label} points lowest`;
  }
  if (up) {
    return `${capital(first.label)} points higher than the map in ${plural(first.higher, 'county', 'counties')}`;
  }
  if (down) {
    return `${capital(last.label)} points lower than the map in ${plural(last.lower, 'county', 'counties')}`;
  }
  return rows.some((r) => r.higher) ? 'No index points higher than the map more often than lower'
    : 'In every county, the indices with a value point to the same phase';
}

// The box of one part of a bar, in px.
const boxOf = (bar) => ({ x0: Math.min(bar.base, bar.x), x1: Math.max(bar.base, bar.x), top: bar.y - bar.height / 2, height: bar.height });

// A line around each bar and between its parts, so white Phase 0 has an edge and the parts show in black and white. A
// part too narrow for the line keeps its color instead.
function barEdges(parts) {
  return {
    id: 'planEdges',
    beforeDatasetsDraw(c) {
      const { left, right } = c.chartArea;
      const { ctx } = c;
      ctx.save();
      ctx.strokeStyle = EDGE;
      ctx.lineWidth = 2;                 // the bars cover its inner half
      c.getDatasetMeta(0).data.map(boxOf).forEach(({ top, height }) => ctx.strokeRect(left, top, right - left, height));
      ctx.restore();
    },
    afterDatasetsDraw(c) {
      const { ctx } = c;
      ctx.save();
      ctx.fillStyle = EDGE;
      parts.forEach((part, d) => c.getDatasetMeta(d).data.map(boxOf).forEach(({ x0, x1, top, height }) => {
        if (d && x1 - x0 >= MIN_PART) {
          ctx.fillRect(x0 - 0.5, top, 1, height);
        }
      }));
      ctx.restore();
    },
  };
}

// The county the pointer is on in the map: the part it belongs to in every row, so its indices can be read here too.
function countyMarks(all, map, plan) {
  return {
    id: 'planCounty',
    afterDatasetsDraw(c) {
      const fips = c.$mapPlace && c.$mapPlace.fips;     // set by js/chart-panel.js
      if (!fips || !plan.counties[fips]) {
        return;
      }
      const { lined, middle } = lineUp(plan, fips);
      const { ctx } = c;
      ctx.save();
      all.forEach((r, i) => {
        const phase = r === map ? (lined.length ? lined[middle].phase : null) : plan.counties[fips][r.order].phase;
        const { x0, x1, top, height } = boxOf(c.getDatasetMeta(phase === null ? plan.phases.length : phase).data[i]);
        [['#FFFFFF', 5], [NAVY, 3]].forEach(([color, width]) => {
          ctx.strokeStyle = color;
          ctx.lineWidth = width;
          ctx.strokeRect(x0 + 1, top + 1, Math.max(2, x1 - x0 - 2), height - 2);
        });
      });
      ctx.restore();
    },
  };
}

const andList = (items) => [items.slice(0, -1).join(', '), items.at(-1)].filter((x) => x !== '').join(' and ');

// The name of each row, the number of counties in each part of its bar, the ring around the map's row, and beside each
// index how often it points higher or lower than the map.
function rowWords(all, map, parts, size, place) {
  return {
    id: 'planRows',
    afterDatasetsDraw(c) {
      const { left, right } = c.chartArea;
      const { ctx } = c;
      ctx.save();
      ctx.textBaseline = 'middle';
      const unnamed = [];                 // the parts of the map's row too narrow for their number
      parts.forEach((part, d) => {
        c.getDatasetMeta(d).data.forEach((bar, i) => {
          const n = part.of(all[i]);
          const width = Math.abs(bar.x - bar.base);
          const words = [`${part.text}: ${plural(n, 'county', 'counties')}`, `${part.text}: ${n}`, String(n)];
          ctx.font = font(size, all[i] === map ? 700 : 500);
          const text = words.slice(all[i] === map || part.color === NO_VALUE ? 0 : 2).find((t) => ctx.measureText(t).width <= width - 6);
          if (n && text) {
            wordsOnColor(ctx, text, (bar.x + bar.base) / 2, bar.y + 0.5, part.ink, place.print);
          } else if (n && all[i] === map) {
            unnamed.push({ n, words: words[0], name: part.text.replace('Phase ', '').toLowerCase(), atEnd: Math.max(bar.x, bar.base) >= right - 1 });
          }
        });
      });
      const bars = c.getDatasetMeta(0).data;
      const bar = bars[all.indexOf(map)];
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2.5;
      ctx.strokeRect(left - 1.5, bar.y - bar.height / 2 - 1, right - left + 3, bar.height + 2);   // clear of a narrow part at the end
      all.forEach((r, i) => {
        ctx.font = font(size, r === map ? 700 : 400);
        ctx.fillStyle = r === map ? NAVY : INK;
        ctx.textAlign = 'right';
        ctx.fillText(r.short, left - 7, bars[i].y + 0.5);
        ctx.textAlign = 'left';
        if (place.phone) {
          const last = r === map && unnamed.find((part) => part.atEnd);
          if (last) {
            ctx.fillText(String(last.n), right + 4, bars[i].y + 0.5);
          }
        } else {
          // Three small phases at once have room in full on a wide screen only: "Phases 2, 3 and 4: 3, 3 and 2".
          const texts = r === map && unnamed.length ? [unnamed.map((part) => part.words).join(', '),
            `Phases ${andList(unnamed.map((part) => part.name))}: ${andList(unnamed.map((part) => part.n))}`]
            : [r === map ? 'Middle of each county\'s indices'
              : [r.higher && `Higher than the map in ${r.higher}`, r.lower && `${r.higher ? 'lower' : 'Lower than the map'} in ${r.lower}`].filter(Boolean).join(', ') || 'Same as the map everywhere'];
          ctx.fillText(texts.find((t) => right + 12 + ctx.measureText(t).width <= c.width) || texts.at(-1), right + 12, bars[i].y + 0.5);
        }
      });
      ctx.restore();
    },
  };
}
