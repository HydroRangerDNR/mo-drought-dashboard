// "About this map", folded at the foot of the data card: what the map view on screen shows and how to read it, in two or
// three plain sentences, and the note that goes for every view. (Findings are in the paragraph and the numbers; sources
// and their dates are in the Sources window.) A view without words here gets the note alone.
const RAIN_SOURCE = 'The amounts are National Weather Service estimates from radar and rain gauges.';
const NORMAL_RAIN = 'Normal is the 1991-2020 average for the same days.';
const ODDS = 'When there is no signal, below, near and above normal have the same chance, 33% each.';
const CLICK_WELL = 'Click a well for its charts. The same click selects its county.';

const ABOUT = {
  // Better or worse, a mode of the Drought Monitor view with a map of its own.
  change: ['Each county\'s Drought Monitor category in the week you pick, compared with the latest map. Blue-green counties '
    + 'got better, brown ones worse, gray ones stayed the same.',
  'A step is one category: no drought, then D0 to D4. A county counts at the worst category that, with anything worse, covers '
    + '10% or more of it.'],
  dm: ['Drought experts draw the U.S. Drought Monitor every week from rain, soil, stream and other data.',
    'A county is named by the worst category that, with anything worse, covers 10% or more of it.'],
  soil: ['How wet the top 100 cm of soil (about 3 feet) is, compared with the same date in past years.',
    '"Driest 5%" means drier than in 95 of 100 past years. A NASA computer model works it out; it is not measured in '
    + 'the ground.'],
  pdsi: ['The Palmer index weighs rain against the water that heat takes away, over many months. Near 0 is normal; '
    + '-4 or lower is extremely dry.',
  'The map is updated about every 5 days. The county values are monthly.'],
  eddi: ['How thirsty the air was over 2 weeks: how much water sun, heat, wind and dry air could draw from soil and '
    + 'plants, compared with the same weeks in past years.',
  'A thirsty spell often comes before a drought that builds fast.'],
  rare: ['Each county\'s Palmer index for the latest month, ranked against the same month of every year since 1895.',
    'The Palmer index weighs rain against the water that heat takes away, over many months.'],
  plan: ['Each index in the 2023 Missouri Drought Mitigation and Response Plan points to a phase. The color is the '
    + 'middle one of a county\'s primary indices.',
  'Taking the middle one is this dashboard\'s reading. State officials declare phases, not this map.'],
  reports: ['Each point is a report from a volunteer observer in the last 60 days, colored by the condition they chose.',
    'Places are rounded for privacy. Click a point to read the report.'],
  p30: [`Rain in the last 30 days as a percent of normal: 100% is normal, 50% is half of it. ${NORMAL_RAIN}`,
    RAIN_SOURCE],
  r7: [`Rain in the last 7 days, in inches. ${RAIN_SOURCE}`],
  d120: [`Rain in the last 120 days minus the normal amount, in inches. ${NORMAL_RAIN}`, RAIN_SOURCE],
  qpf: ['The total rain the National Weather Service expects over the next 7 days, in inches.',
    'It is a forecast: the rain that falls can differ.'],
  flow: ['Each circle is a streamgage. The color compares its flow with the same date in past years.',
    'Click a streamgage for its charts. The same click selects its county.'],
  dcast: ['For each streamgage, the U.S. Geological Survey forecasts whether flow will be unusually low (streamflow '
    + 'drought) 1 to 13 weeks from now.',
  'The Survey says its forecasts are most reliable in the first 4 to 6 weeks.',
  'The slider picks the week. Click a streamgage for its forecast week by week.'],
  res: ['Each diamond is a lake. The color compares its level with its normal pool, the level the lake is held at when '
    + 'it stores no flood water.',
  'Click a lake for its charts.'],
  wlvl: ['Each square is a monitoring well. The color compares its water level with past years at this time of year.',
    CLICK_WELL],
  wtr: ['Each symbol is a monitoring well: its water level rose, held steady or fell over the last 30 days. It does not '
    + 'say if the level is high or low.',
  CLICK_WELL],
  c610p: ['The chance that rain on these days will be above or below normal. It does not say how much will fall.', ODDS],
  c814p: ['The chance that rain on these days will be above or below normal. It does not say how much will fall.', ODDS],
  c610t: ['The chance that these days will be warmer or colder than normal. It does not say by how much.', ODDS],
  c814t: ['The chance that these days will be warmer or colder than normal. It does not say by how much.', ODDS],
  haz: ['The drought risk area in the National Oceanic and Atmospheric Administration\'s hazards outlook for the next 3 to '
    + '7 days. Forecasters draw it where the Drought Monitor shows severe drought (D2) or worse.',
  'It is an outlook, not a Drought Monitor category.'],
};
const FOR_EVERY_VIEW = 'For awareness only. Data are provisional. Sources and dates: menu at top right.';

// view: the map view, or 'change' while Better or worse is on.
export function drawAbout(view) {
  document.getElementById('sidebar-note').replaceChildren(...[...(ABOUT[view] || []), FOR_EVERY_VIEW].map((text) => {
    const line = document.createElement('p');
    line.textContent = text;
    return line;
  }));
}
