// The sidebar: "Map view" with the current view under it, the map view buttons of the current topic, a reset icon
// (shown once the view is not the topic's first one) and the note pinned to the bottom.
import { state, setState, viewsOf, viewLabel, onStateChange } from './state.js';
import { setupPills, renderPills } from './pills.js';

export function setupSidebar(meta) {
  // The note is HTML written by the data pipeline (meta.sidebar_note_html) and is meant to be inserted as HTML.
  document.getElementById('sidebar-note').innerHTML = meta.sidebar_note_html || '';

  const pills = document.getElementById('view-pills');
  setupPills(pills, (view) => setState({ view }));
  document.getElementById('view-reset').addEventListener('click', () => {
    const first = viewsOf(state.topic)[0];
    if (first) {
      setState({ view: first.key });
    }
  });

  const draw = () => {
    const views = viewsOf(state.topic);
    renderPills(pills, views, state.view);
    document.getElementById('view-current').textContent = viewLabel(state.view);
    document.getElementById('view-reset').hidden = !views.length || views[0].key === state.view;
  };
  draw();
  onStateChange((s, changed) => {
    if (changed.topic || changed.view) {
      draw();
    }
  });
}
