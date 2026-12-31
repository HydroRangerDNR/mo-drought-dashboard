// Keyboard shortcuts: 1-5 pick a topic, Left/Right step through the topic's map views, "/" opens the county search,
// Esc closes the open pop-up, search box or window first and otherwise returns to statewide.
// Shortcuts are ignored while typing in a text box and when a modifier key (Ctrl, Alt, Cmd) is held.
import { state, setState, viewsOf, isStatewide } from './state.js';

function isTyping(target) {
  return target instanceof HTMLElement
    && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
}

function stepView(step) {
  const views = viewsOf(state.topic);
  const index = views.findIndex((b) => b.key === state.view);
  const next = views[index + step];
  if (next) {
    setState({ view: next.key });
  }
}

// actions: {topics, openSearch, closeOverlays() -> true if something was closed, goStatewide, windowOpen()}.
export function setupKeyboard(actions) {
  document.addEventListener('keydown', (event) => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.defaultPrevented) {
      return;
    }
    if (actions.windowOpen()) {
      // An open window (Sources, hydrographs) handles its own keys (Esc closes it).
      return;
    }
    if (event.key === 'Escape') {
      if (!actions.closeOverlays() && !isStatewide()) {
        actions.goStatewide();
      }
      return;
    }
    if (isTyping(event.target)) {
      return;
    }
    if (/^[1-9]$/.test(event.key)) {
      const topic = actions.topics[Number(event.key) - 1];
      if (topic) {
        setState({ topic });
      }
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      // Arrow keys on the map canvas pan the map, and on a slider move it; leave those alone.
      if (event.target.closest && event.target.closest('.maplibregl-canvas-container, input[type="range"]')) {
        return;
      }
      event.preventDefault();
      stepView(event.key === 'ArrowRight' ? 1 : -1);
    } else if (event.key === '/') {
      event.preventDefault();
      actions.openSearch();
    }
  });
  setupSkipLink();
}

// "Skip to the summary" (index.html) moves the focus to the story card. It does not follow its #story-card link,
// because the address after # holds the map's state and changing it would reset the map.
function setupSkipLink() {
  const link = document.getElementById('skip-link');
  const card = document.getElementById('story-card');
  link.addEventListener('click', (event) => {
    event.preventDefault();
    // A card that scrolls is already focusable (rail-scroll.js). Otherwise it is made focusable only until the focus
    // leaves, so a mouse click on the card does not take the focus.
    if (!card.hasAttribute('tabindex')) {
      card.tabIndex = -1;
      card.addEventListener('blur', () => card.removeAttribute('tabindex'), { once: true });
    }
    card.focus();
  });
}
