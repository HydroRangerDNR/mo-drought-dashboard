// The hazards outlook, days 3-7: which counties are in its drought risk area, and what is the drought there now? One
// square per county, grouped by the county's Drought Monitor category today, filled purple by the share of the county
// that is in the risk area. The groups make the outlook's own rule plain: the area marks places already in severe drought (D2)
// or worse; it does not say drought will spread. Values: dock/haz.json (pipeline/features/g_outlook.py).
import { chartConfig, dayNumber, plural, INK, INK2, NAVY, FONT_FAMILY } from './tools.js';
import { daysText, keepDates, todayInMissouri } from './outlook.js';

export const files = ['dock/haz.json'];

// name: with room for two lines of words; brief: for one line, or where the groups are narrow; short: on a phone; title: in
// the chart's title.
const GROUPS = [
  { now: -1, name: 'No dryness', brief: 'No dryness', title: 'no dryness', short: 'None' },
  { now: 0, name: 'Abnormally dry (D0)', brief: 'Abnormally dry (D0)', title: 'abnormally dry, D0', short: 'D0' },
  { now: 1, name: 'Moderate drought (D1)', brief: 'Moderate (D1)', title: 'moderate drought, D1', short: 'D1' },
  { now: 2, name: 'Severe drought (D2)', brief: 'Severe (D2)', title: 'severe drought, D2', short: 'D2' },
  { now: 3, name: 'Extreme drought (D3)', brief: 'Extreme (D3)', title: 'extreme drought, D3', short: 'D3' },
  { now: 4, name: 'Exceptional drought (D4)', brief: 'Exceptional (D4)', title: 'exceptional drought, D4', short: 'D4' },
  { now: null, name: 'No Drought Monitor data', brief: 'No data', title: '', short: 'No data' },
];
const LINE = 14;          // px, a line of words
const GAP = 2;            // px between squares
const EDGE = 4;           // px around the drawing
const LOW = 110;          // px: a dock lower than this (a short laptop window) gets one line of words per group
const WORDS = 152;        // px: the width of a group's words in full
const APART = 16;         // px between groups
const LETTER = 7;         // px: a letter of the brief names, at most
const daysOf = (file) => (file.start && file.end ? daysText(file) : 'days 3-7');
const isWhole = (county) => county.share !== null && county.share >= 99.5;

// A county the area only touches.
const isEdge = (county) => county.in && county.share !== null && county.share < 1;

// "all of the county", "about 24% of the county", "less than 1% of the county".
function coverText(county) {
  if (county.share === null) {
    return 'part of the county';
  }
  return `${isWhole(county) ? 'all' : county.share < 1 ? 'less than 1%' : `about ${Math.round(county.share)}%`} of the county`;
}

// How many counties of a group the area reaches: "Area reaches all 15", "Area reaches 2 of 16", "Area reaches none of 50".
function reachText(group) {
  const inside = group.counties.filter((county) => county.in).length;
  const n = group.counties.length;
  return `Area reaches ${inside === n ? `all ${n}` : `${inside || 'none'} of ${n}`}`;
}

function titleOf(place, file, inside, severe) {
  const days = daysOf(file);
  if (place.statewide) {
    if (!inside.length) {
      return `No Missouri county is in the drought risk area for ${days}`;
    }
    const both = severe.filter((c) => c.in).length;
    if (!severe.length) {
      return `The drought risk area for ${days} reaches ${plural(inside.length, 'county', 'counties')}`;
    }
    if (severe.length === 1) {
      return `The one county in severe drought or worse is ${both ? 'in' : 'outside'} the risk area for ${days}`;
    }
    const who = both === severe.length ? `all ${severe.length}` : `${both} of ${severe.length}`;
    return `The ${days} risk area reaches ${who} counties in severe drought or worse`;
  }
  const county = file.counties[place.fips];
  const now = GROUPS.find((group) => group.now === county.now).title;
  const where = !county.in ? 'outside' : isEdge(county) ? 'at the edge of' : isWhole(county) ? 'in' : 'partly in';
  return `${place.name}${now ? ` (${now})` : ''} is ${where} the risk area for ${days}`;
}

// ------------------------------------------------------------------ the layout
// Where every square goes, in px: the largest squares with which all groups fit side by side. Done again whenever the
// chart gets a new size (the dock's line of words changes its height, and the printed page has its own). pick: the county the
// reader chose; its square is at the bottom of its group's first column, so its name fits under it (a low dock and a
// phone have no room for the name; the square's thick frame and the title say it).
// room: { phone, low (one line of words), narrow (a tablet or the printed page: brief words) }.
function layout(groups, width, height, pick, { phone, low, narrow }) {
  const top = (low ? 1 : 2) * LINE + 9;
  const bottom = pick && !low && !phone ? LINE + 3 : 1;
  const least = (group) => (phone ? 44 : low ? 135 : narrow ? group.brief.length * LETTER : WORDS);   // the width of its words
  const between = phone || low || narrow ? 8 : APART;
  let size = phone ? 14 : 34;
  let rows;
  const columns = (group) => Math.ceil(group.counties.length / rows);
  const wide = (group) => Math.max(least(group), columns(group) * size);
  do {
    size -= 0.5;
    rows = Math.max(1, Math.floor((height - top - bottom) / size));
  } while (size > 5 && groups.reduce((sum, g) => sum + wide(g), 0) + between * (groups.length - 1) > width);
  const squares = [];
  let x = 1;
  groups.forEach((group) => {
    group.x = x;
    group.wide = Math.max(phone ? 30 : 60, columns(group) * size - GAP);
    const list = [...group.counties];
    const at = list.findIndex((c) => c.fips === pick);
    if (at >= 0) {
      list.splice(Math.min(rows, list.length) - 1, 0, list.splice(at, 1)[0]);
    }
    list.forEach((county, i) => {
      const [left, down] = [x + Math.floor(i / rows) * size, top + (i % rows) * size];
      const half = (size - GAP) / 2;
      squares.push({ left, top: down, x: (left + half) / width, y: (down + half) / height, county });   // x, y: of the scales, 0 to 1
    });
    x += wide(group) + between;
  });
  return { squares, side: size - GAP };
}

// The groups' words with a bar in the Drought Monitor's color, and the squares, filled from the bottom by the share of
// the county that is in the risk area.
function drawing({ groups, laid, purple, colors, pick, room, name }) {
  const { phone, low, narrow } = room;
  return {
    id: 'hazardSquares',
    beforeUpdate(c) {
      Object.assign(laid, layout(groups, c.width - 2 * EDGE, c.height - 2 * EDGE, pick, room));
      const [squares] = c.data.datasets;
      squares.data = laid.squares;
      squares.radius = laid.side / Math.SQRT2;
      squares.hoverRadius = squares.radius;
    },
    beforeDatasetsDraw(c) {
      const { ctx } = c;
      const { side } = laid;
      const text = (words, px, py, bold, color = INK) => {
        ctx.font = `${bold ? '600 ' : ''}${phone ? 10.5 : 12}px ${FONT_FAMILY}`;
        ctx.fillStyle = color;
        ctx.fillText(words, px, py);
      };
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.font = `600 ${phone ? 10.5 : 12}px ${FONT_FAMILY}`;
      groups.forEach((group) => {
        const left = EDGE + group.x;
        const inside = group.counties.filter((county) => county.in).length;
        const of = `${inside} of ${group.counties.length}`;
        if (low) {
          text(`${group.brief}: ${of}`, left, EDGE + LINE / 2, true);
        } else {
          text(phone ? group.short : narrow ? group.brief : group.name, left, EDGE + LINE / 2, true);
          text(phone || narrow ? of : reachText(group), left, EDGE + 1.5 * LINE, false, inside ? INK : INK2);
        }
        const barTop = EDGE + (low ? 1 : 2) * LINE + 1;
        ctx.fillStyle = colors[group.now] || '#FFFFFF';
        ctx.strokeStyle = INK2;
        ctx.lineWidth = 0.7;
        ctx.fillRect(left, barTop, group.wide, 4);
        ctx.strokeRect(left, barTop, group.wide, 4);
      });
      laid.squares.forEach(({ left, top, county }) => {
        const [x0, y0] = [EDGE + left, EDGE + top];
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(x0, y0, side, side);
        if (county.in) {
          const share = county.share === null ? 50 : county.share;    // partly inside, by how much is not known
          const tall = Math.max(1.5, (side * share) / 100);         // the edge of a county shows as a thin line
          ctx.fillStyle = purple;
          ctx.fillRect(x0, y0 + side - tall, side, tall);
        }
        ctx.strokeStyle = county.in ? INK : '#8A97A6';
        ctx.lineWidth = 0.8;
        ctx.strokeRect(x0, y0, side, side);
      });
      laid.squares.filter(({ county }) => county.fips === pick).forEach(({ left, top }) => {     // the county the reader chose
        const [x0, y0] = [EDGE + left, EDGE + top];
        ctx.strokeStyle = NAVY;
        ctx.lineWidth = 2.4;
        ctx.strokeRect(x0 - 1.2, y0 - 1.2, side + 2.4, side + 2.4);      // around the square, so a small share still shows
        if (!low && !phone) {
          const most = c.width - 6 - ctx.measureText(name).width;   // a name near the right edge moves left
          text(name, Math.min(x0 - 1, most), y0 + side + LINE / 2 + 4, true, NAVY);
        }
      });
      ctx.restore();
    },
    // The county the pointer is on in the map: a frame around its square (render.js marks dots with a circle, which would
    // cross the squares next to it).
    afterDatasetsDraw(c) {
      const { ctx } = c;
      const place = c.$mapPlace;
      ctx.save();
      ctx.strokeStyle = NAVY;
      ctx.lineWidth = 2;
      laid.squares.filter(({ county }) => place && county.fips === place.fips)
        .forEach(({ left, top }) => ctx.strokeRect(EDGE + left - 1, EDGE + top - 1, laid.side + 2, laid.side + 2));
      ctx.restore();
    },
  };
}

// ------------------------------------------------------------------ the chart
export function build(place, [file]) {
  const all = file ? Object.entries(file.counties).map(([fips, county]) => ({ fips, ...county })) : [];
  if (!all.length || (!place.statewide && !file.counties[place.fips])) {
    return { title: `${place.name}: hazards outlook`, empty: 'The hazards outlook could not be downloaded today. See Sources.' };
  }
  if (file.end && dayNumber(file.end) < todayInMissouri(file)) {
    return { title: `${place.name}: hazards outlook`, empty: `The newest hazards outlook is for ${daysOf(file)}, which has passed. See Sources.` };
  }
  const nameOf = (fips) => place.counties.get(fips).county_name;
  const inside = all.filter((county) => county.in);
  const severe = all.filter((county) => county.now !== null && county.now >= 2);
  const groups = GROUPS.map((group) => ({
    ...group,
    counties: all.filter((county) => county.now === group.now)
      .sort((a, b) => b.in - a.in || (b.share || 0) - (a.share || 0) || nameOf(a.fips).localeCompare(nameOf(b.fips))),
  })).filter((group) => group.counties.length);
  const pick = place.statewide ? null : place.fips;
  const low = !place.phone && place.height < LOW;
  const narrow = !place.phone && !low && groups.length * (WORDS + APART) - APART > place.width - 2 * EDGE;
  const room = { phone: place.phone, low, narrow };
  const laid = layout(groups, place.width - 2 * EDGE, place.height - 2 * EDGE, pick, room);
  const purple = place.meta.view_classes.haz[0][0];
  const colors = Object.fromEntries(place.meta.view_classes.dm.map(([color], index) => [index, color]));
  const now = (county) => GROUPS.find((group) => group.now === county.now).name;
  const title = titleOf(place, file, inside, severe);
  return {
    title: place.phone ? keepDates(title) : title,
    note: 'One square per county, filled by its share in the risk area',
    key: [{ color: purple, text: 'In the risk area' }, { color: '#FFFFFF', text: 'Outside' }],
    summary: `${plural(inside.length, 'county', 'counties')} of ${all.length} ${inside.length === 1 ? 'is' : 'are'} at least partly in the drought risk area for ${daysOf(file)}. By Drought `
      + `Monitor category now: ${groups.map((g) => `${g.name}, ${g.counties.filter((c) => c.in).length} of ${g.counties.length}`).join('; ')}.`,
    table: {
      columns: ['county', 'Drought Monitor category now', `in the drought risk area ${daysOf(file)}`, 'share of the county in it (%)'],
      rows: all.map((county) => [nameOf(county.fips), now(county), county.in ? 'yes' : 'no', county.share === null ? 'Not available' : county.share]),
    },
    config: chartConfig({
      type: 'scatter',
      datasets: [{
        data: laid.squares,
        pointStyle: 'rect',
        backgroundColor: 'rgba(0, 0, 0, 0)',
        borderColor: 'rgba(0, 0, 0, 0)',
        hoverBackgroundColor: 'rgba(0, 0, 0, 0)',
        hoverBorderColor: NAVY,
        hoverBorderWidth: 2,
        clip: false,
      }],
      options: { layout: { padding: EDGE, autoPadding: false } },
      x: { type: 'linear', display: false, min: 0, max: 1, offset: false },
      y: { type: 'linear', display: false, min: 0, max: 1, reverse: true, offset: false },
      interaction: { mode: 'nearest', intersect: true },
      tooltip: {
        callbacks: {
          title: ([hit]) => nameOf(hit.raw.county.fips),
          label: ({ raw: { county } }) => [
            county.in ? `In the risk area for ${daysOf(file)}: ${coverText(county)}` : `Outside the risk area for ${daysOf(file)}`,
            `Drought Monitor now: ${now(county)}`,
          ],
        },
      },
      plugins: [drawing({ groups, laid, purple, colors, pick, room, name: pick && nameOf(pick) })],
    }),
    placeOf: ({ index }) => ({ fips: laid.squares[index].county.fips }),
    elementsOf: () => [],        // the drawing marks the map's county itself, above
  };
}
