// Rail panels whose text is longer than their space scroll on their own, as in Dashboards. So that this can be seen and
// keyboard users can scroll them too, a panel that overflows gets a thin scrollbar that shows, the keyboard focus
// (tabindex 0) with a name such as "Numbers, scrolls", and a soft fade along its bottom edge while more text is below
// (layout.css .is-scrollable, .has-more). A panel whose text fits is left exactly as it is. On a phone the panels are
// as tall as their text, so none of this applies there.
const PANELS = [
  ['take', 'Takeaway'],
  ['nums', 'Numbers'],
  ['chart-title', 'Chart title'],
  ['chart-note', 'Chart note'],
];

let frame = 0;

function overflows(panel) {
  return getComputedStyle(panel).overflowY !== 'visible' && panel.scrollHeight > panel.clientHeight + 1;
}

function update(panel, name) {
  const scrolls = overflows(panel);
  if (scrolls && !panel.classList.contains('is-scrollable')) {
    panel.classList.add('is-scrollable');
    panel.tabIndex = 0;
    panel.setAttribute('role', 'region');
    panel.setAttribute('aria-label', `${name}, scrolls`);
  } else if (!scrolls && panel.classList.contains('is-scrollable')) {
    panel.classList.remove('is-scrollable');
    panel.removeAttribute('tabindex');
    panel.removeAttribute('role');
    panel.removeAttribute('aria-label');
  }
  panel.classList.toggle('has-more', scrolls && panel.scrollTop + panel.clientHeight < panel.scrollHeight - 1);
}

// Checks every panel once, at the next frame (a change of place or view changes several panels at once).
function updateSoon() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(() => {
    PANELS.forEach(([id, name]) => update(document.getElementById(id), name));
  });
}

export function setupRailScroll() {
  const resize = 'ResizeObserver' in window ? new ResizeObserver(updateSoon) : null;
  // New text in a panel (a new place or view, or a feature module filling it in) can change whether it overflows.
  const change = new MutationObserver(updateSoon);
  PANELS.forEach(([id, name]) => {
    const panel = document.getElementById(id);
    if (resize) resize.observe(panel);
    change.observe(panel, { childList: true, subtree: true, characterData: true });
    panel.addEventListener('scroll', () => update(panel, name), { passive: true });
  });
  window.addEventListener('resize', updateSoon);
  updateSoon();
}
