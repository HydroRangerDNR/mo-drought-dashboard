// The header: title, "Data refreshed" line, the Topic buttons with the current topic under the "Topic" label, the
// reset icon (shown once the topic is not the first one, as Dashboards does) and the menu button for the Sources window.
import { state, setState, defaultTopic, onStateChange } from './state.js';
import { setupPills, renderPills } from './pills.js';

export function setupHeader(meta, openSources) {
  document.getElementById('page-title').textContent = meta.title || 'Missouri Drought Dashboard';
  document.getElementById('subtitle').textContent = meta.subtitle || '';
  if (meta.title) {
    document.title = meta.title;
  }

  const pills = document.getElementById('topic-pills');
  setupPills(pills, (topic) => setState({ topic }));
  document.getElementById('topic-reset').addEventListener('click', () => setState({ topic: defaultTopic() }));
  document.getElementById('menu-btn').addEventListener('click', openSources);

  const draw = () => {
    renderPills(pills, meta.topics.map((t) => ({ key: t, label: t })), state.topic);
    document.getElementById('topic-current').textContent = state.topic;
    document.getElementById('topic-reset').hidden = state.topic === defaultTopic();
  };
  draw();
  onStateChange((s, changed) => {
    if (changed.topic) {
      draw();
    }
  });
}
