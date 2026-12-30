// The floating cards (story and data) and the dock's text lines scroll on their own when their text is longer than
// their space. So that this can be seen and keyboard users can scroll them too, one that overflows gets a thin
// scrollbar that shows, the keyboard focus (tabindex 0) with a name such as "Numbers, scrolls", and a soft fade along
// its bottom edge while more text is below (layout.css .is-scrollable, .has-more). One whose text fits is left exactly
// as it is. (The panels inside the cards are as tall as their text; the card around them scrolls.)
const PANELS = [
  ['story-card', 'Summary'],
  ['data-card', 'Numbers'],
  ['chart-title', 'Chart title'],
  ['chart-note', 'Chart note'],
];

let frame = 0;

function overflows(panel) {
  return getComputedStyle(panel).overflowY !== 'visible' && panel.scrollHeight > panel.clientHeight + 1;
}

// A card keeps its own name and role (it is a landmark); a plain panel gets the region role while it scrolls.
function markScrollable(panel, name) {
  panel.classList.add('is-scrollable');
  panel.tabIndex = 0;
  if (panel.tagName === 'DIV') {
    panel.setAttribute('role', 'region');
  }
  panel.dataset.label = panel.getAttribute('aria-label') || '';
  panel.setAttribute('aria-label', `${name}, scrolls`);
}

function unmarkScrollable(panel) {
  panel.classList.remove('is-scrollable');
  panel.removeAttribute('tabindex');
  if (panel.tagName === 'DIV') {
    panel.removeAttribute('role');
  }
  if (panel.dataset.label) {
    panel.setAttribute('aria-label', panel.dataset.label);
  } else {
    panel.removeAttribute('aria-label');
  }
  delete panel.dataset.label;
}

function update(panel, name) {
  const scrolls = overflows(panel);
  if (scrolls && !panel.classList.contains('is-scrollable')) {
    markScrollable(panel, name);
  } else if (!scrolls && panel.classList.contains('is-scrollable')) {
    unmarkScrollable(panel);
  }
  panel.classList.toggle('has-more', scrolls && panel.scrollTop + panel.clientHeight < panel.scrollHeight - 1);
}

function panels() {
  return PANELS.map(([id, name]) => [document.getElementById(id), name]).filter(([panel]) => panel);
}

// Checks every panel once, at the next frame (a change of place or view changes several panels at once).
function updateSoon() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    panels().forEach(([panel, name]) => update(panel, name));
  });
}

export function setupRailScroll() {
  const resize = 'ResizeObserver' in window ? new ResizeObserver(updateSoon) : null;
  // New text in a panel (a new place or view, or a feature module filling it in) can change whether it overflows.
  const change = new MutationObserver(updateSoon);
  panels().forEach(([panel, name]) => {
    if (resize) resize.observe(panel);
    change.observe(panel, { childList: true, subtree: true, characterData: true });
    panel.addEventListener('scroll', () => update(panel, name), { passive: true });
  });
  window.addEventListener('resize', updateSoon);
  updateSoon();
}
