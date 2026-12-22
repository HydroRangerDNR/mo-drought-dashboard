// Test probe for the feature-module framework (served by tests/ui_v2.py in place of a real module): it uses every hook
// and writes down what it was given in window.__probe, for the checks to read.
const seen = {
  setup: 0, views: [], cards: [], menu: 0, controls: 0, clicked: 0, chartCalls: 0,
};
window.__probe = seen;

export function setup(ctx) {
  seen.setup += 1;
  // The checks call the context's functions directly too.
  window.__probeCtx = ctx;
  seen.ctxKeys = Object.keys(ctx).sort();
  seen.hasMap = Boolean(ctx.map && ctx.map.getStyle());
  seen.startState = { topic: ctx.state.topic, view: ctx.state.view, county: ctx.state.county };
  ctx.state.subscribe((state, changed) => {
    seen.lastState = state;
    seen.lastChanged = changed;
  });
}

export function onView(viewKey, ctx) {
  seen.views.push([viewKey, ctx.active]);
}

export function popupCards(feature, ctx) {
  seen.cards.push([feature.kind, feature.view, Array.isArray(feature.lngLat)]);
  if (feature.kind === 'well') {
    return [];
  }
  // An answer that comes a little later, as from a module that fetches something first.
  return new Promise((resolve) => {
    setTimeout(() => resolve([
      {
        title: 'Probe chart',
        subtitle: 'Probe subtitle',
        key: [{ mark: 'line', color: '#1F5FA8', text: 'Probe' }, { mark: 'band', color: '#9BC', text: 'Probe band' }],
        chart: async () => {
          seen.chartCalls += 1;
          const points = [[Date.UTC(2026, 0, 1), 1], [Date.UTC(2026, 5, 1), 3], [Date.UTC(2026, 11, 1), 2]];
          return ctx.charts.timeSeriesChart({ series: [{ label: 'Probe', points }], unit: 'feet' });
        },
      },
      { title: 'Probe message', message: 'Probe sentence.' },
      {
        title: 'Probe failure',
        chart: () => {
          throw new Error('deliberate probe failure');
        },
      },
    ]), 50);
  });
}

export function menuItems(ctx) {
  seen.menu += 1;
  return [{
    label: 'Probe item',
    onSelect: () => ctx.popup.open({
      title: 'Probe page',
      content: 'Probe content',
      cards: [{ title: 'Probe card', message: 'Probe card text.' }],
    }),
  }];
}

export function mapControls(ctx) {
  seen.controls += 1;
  return [{
    icon: 'M2 8h12M8 2v12',
    label: 'Probe control',
    onClick: () => {
      seen.clicked += 1;
    },
  }];
}
