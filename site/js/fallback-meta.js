// Built-in copies of the fixed parts of data/meta.json (written by pipeline/sections/s10_export.py from the notebook's
// dashboard definition). They are used only when meta.json cannot be loaded, or lacks one of these entries, so the
// page still shows its buttons, legend wording and 'no data' sentences. Keep them in step with the pipeline.
const NOTE_STYLE = 'font-size:12.5px;color:#4C5868;line-height:1.45;margin:0 0 8px';

export const FALLBACK_META = {
  title: 'Missouri Drought Dashboard',
  statewide_fips: '29000',
  bbox: [-95.8, 35.95, -89.05, 40.65],
  topics: ['Drought', 'Rain', 'Streams', 'Groundwater', 'Outlook'],
  view_buttons: [
    { topic: 'Drought', key: 'dm', label: 'Drought Monitor' },
    { topic: 'Drought', key: 'soil', label: 'Soil moisture' },
    { topic: 'Drought', key: 'pdsi', label: 'Palmer index' },
    { topic: 'Drought', key: 'eddi', label: 'Evaporative demand' },
    { topic: 'Rain', key: 'p30', label: '30 days, % of normal' },
    { topic: 'Rain', key: 'r7', label: 'Last 7 days' },
    { topic: 'Rain', key: 'd120', label: '120 days vs normal' },
    { topic: 'Rain', key: 'qpf', label: 'Next 7 days forecast' },
    { topic: 'Streams', key: 'flow', label: 'Streamflow vs normal' },
    { topic: 'Groundwater', key: 'wlvl', label: 'Level vs normal' },
    { topic: 'Groundwater', key: 'wtr', label: '30-day trend' },
    { topic: 'Outlook', key: 'c610p', label: 'Precipitation, 6-10 days' },
    { topic: 'Outlook', key: 'c814p', label: 'Precipitation, 8-14 days' },
    { topic: 'Outlook', key: 'c610t', label: 'Temperature, 6-10 days' },
    { topic: 'Outlook', key: 'c814t', label: 'Temperature, 8-14 days' },
    { topic: 'Outlook', key: 'haz', label: 'Hazards, 3-7 days' },
  ],
  chart_topic_data: {
    Drought: 'Drought',
    Rain: 'Rain',
    Streams: 'Streams',
    Groundwater: 'Groundwater',
    Outlook: 'Drought',
  },
  site_classes: [
    { color: '#8C510A', label: 'Much below normal' },
    { color: '#D8B365', label: 'Below normal' },
    { color: '#41A35A', label: 'Normal' },
    { color: '#6FB7E0', label: 'Above normal' },
    { color: '#1F5FA8', label: 'Much above normal' },
    { color: '#FFFFFF', label: 'Not ranked' },
  ],
  trend_classes: [
    { color: '#1F5FA8', label: 'Rising' },
    { color: '#BDBDBD', label: 'Steady' },
    { color: '#8C510A', label: 'Falling' },
    { color: '#FFFFFF', label: 'Not enough data' },
  ],
  map_title: 'Click a county for details. Click outside Missouri or press Clear selection to return to statewide.',
  sidebar_note_html: [
    'Find a county by name with the search button on the map.',
    'Streamgages (Streams) and wells (Groundwater): click one for its details. The same click also selects the county '
      + 'it is in.',
    'For awareness only. Data are provisional. Sources and dates: menu at top right.',
  ].map((text) => `<p style='${NOTE_STYLE}'>${text}</p>`).join(''),
  no_data: {
    hero: 'No Drought Monitor statistics for this week yet. See Sources.',
    take: 'No Drought Monitor statistics for this week yet. See Sources.',
    nums: 'No numbers for this place and view yet. See Sources.',
    chart: 'No history to chart for this place and topic.',
    legend: 'No legend for this view.',
  },
  subtitle: '',
  sources_html: '',
};
