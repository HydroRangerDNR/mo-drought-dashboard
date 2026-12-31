// The top bar (#topbar): title, "Data refreshed" line and the Topic tabs, with the screen-reader label "Topic" and the
// current topic. (The reset icon of the Dashboards layout stays in the page but is not shown.) The menu is menu.js.
import { state, setState, defaultTopic, onStateChange } from './state.js';
import { setupPills, renderPills } from './pills.js';

// Draws the Topic buttons and label for a topic (also before the data arrives, from the built-in button list, so the
// header does not move when the data comes in).
export function drawHeader(topics, topic) {
  renderPills(document.getElementById('topic-pills'), topics.map((t) => ({ key: t, label: t })), topic);
  document.getElementById('topic-current').textContent = topic;
  document.getElementById('topic-reset').hidden = topic === topics[0];
}

export function setupHeader(meta) {
  document.getElementById('page-title').textContent = meta.title || 'Missouri Drought Dashboard';
  document.getElementById('subtitle').textContent = meta.subtitle || '';
  if (meta.title) {
    document.title = meta.title;
  }

  const pills = document.getElementById('topic-pills');
  setupPills(pills, (topic) => setState({ topic }));
  document.getElementById('topic-reset').addEventListener('click', () => setState({ topic: defaultTopic() }));

  const draw = () => drawHeader(meta.topics, state.topic);
  draw();
  onStateChange((s, changed) => {
    if (changed.topic) {
      draw();
    }
  });
}
