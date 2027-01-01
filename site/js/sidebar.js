// The map view row (layout 1A: one centered row of buttons under the top bar, #views-row): the map view buttons of
// the current topic and the screen-reader label "Map view" with the current view. (The reset icon of the Dashboards
// layout stays in the page but is not shown.)
import { state, setState, viewsOf, onStateChange } from './state.js';
import { setupPills, renderPills } from './pills.js';

// Draws the map view buttons of a topic (also before the data arrives, from the built-in copy, so the row does not move
// when the data comes in).
export function drawSidebar(meta, topic, view) {
  const views = meta.view_buttons.filter((b) => b.topic === topic);
  renderPills(document.getElementById('view-pills'), views, view);
  const current = views.find((b) => b.key === view);
  document.getElementById('view-current').textContent = current ? current.label : '';
  document.getElementById('view-reset').hidden = !views.length || views[0].key === view;
}

// On a phone the row scrolls sideways: the pressed button is brought into it, so a link to a view far along the row
// shows which map is open. Better or worse (features/change.js) adds its own button to the row and presses it.
function followPressed() {
  const row = document.getElementById('views-row');
  const reveal = () => {
    const pressed = row.querySelector('[aria-pressed="true"]') || row.querySelector('[aria-checked="true"]');
    if (!pressed) {
      return;
    }
    const box = pressed.getBoundingClientRect();
    const view = row.getBoundingClientRect();
    const margin = 32;   // the fade at the row's edge
    if (box.left < view.left || box.right > view.right - margin) {
      row.scrollLeft += box.left - view.left - Math.max(0, (view.width - box.width) / 2);
    }
  };
  new MutationObserver(reveal).observe(row, { subtree: true, childList: true, attributes: true, attributeFilter: ['aria-pressed', 'aria-checked'] });
  reveal();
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
  followPressed();
  onStateChange((s, changed) => {
    if (changed.topic || changed.view) {
      draw();
    }
  });
}
