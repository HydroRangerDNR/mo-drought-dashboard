// The chart of each map view in the bottom dock: view key -> its module in this folder (without ".js"). Every map view
// has a chart made for its data; the Drought Monitor ("dm") is drawn by js/chart-panel.js, because its chart is also
// the look-back's slider (js/chart-scrub.js). "change" is the Better or worse mode of the Drought Monitor view.
// How to write one: README.md in this folder.
export const DOCK_CHARTS = {
  soil: 'soil',
  pdsi: 'pdsi',
  eddi: 'eddi',
  rare: 'rare',
  plan: 'plan',
  reports: 'reports',
  change: 'change',
  p30: 'p30',
  r7: 'r7',
  d120: 'd120',
  qpf: 'qpf',
  flow: 'flow',
  dcast: 'dcast',
  res: 'res',
  wlvl: 'wlvl',
  wtr: 'wtr',
  c610p: 'outlook',
  c814p: 'outlook',
  c610t: 'outlook',
  c814t: 'outlook',
  haz: 'haz',
};
