// The sidebar: "Map view" with the current view under it, the map view buttons of the current topic, a reset icon
// (shown once the view is not the topic's first one) and the note pinned to the bottom.
import { state, setState, viewsOf, onStateChange } from './state.js';
import { setupPills, renderPills } from './pills.js';

// Draws the map view buttons of a topic and the note (also before the data arrives, from the built-in copy, so the
// sidebar does not move when the data comes in). The note is HTML written by the data pipeline
// (meta.sidebar_note_html) and is meant to be inserted as HTML.
export function drawSidebar(meta, topic, view) {
  const views = meta.view_buttons.filter((b) => b.topic === topic);
  renderPills(document.getElementById('view-pills'), views, view);
  const current = views.find((b) => b.key === view);
  document.getElementById('view-current').textContent = current ? current.label : '';
  document.getElementById('view-reset').hidden = !views.length || views[0].key === view;
  document.getElementById('sidebar-note').innerHTML = meta.sidebar_note_html || '';
}

export function setupSidebar(meta) {
  const pills = document.getElementById('view-pills');
  setupPills(pills, (view) => setState({ view }));
  document.getElementById('view-reset').addEventListener('click', () => {
    const first = viewsOf(state.topic)[0];
    if (first) {
      setState({ view: first.key });
    }
  });

  const draw = () => drawSidebar(meta, state.topic, state.view);
  draw();
  onStateChange((s, changed) => {
    if (changed.topic || changed.view) {
      draw();
    }
  });
}
