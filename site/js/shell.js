// The parts of the floating-card layout (1A) that need a script:
// - The open area of the map (#map-open, the part the cards leave free) is measured into the CSS variables --open-top,
//   --open-left, --open-right and --open-bottom (px from each window edge), so the map's buttons sit at its edges on
//   any screen, also on a phone where the cards' heights follow their text.
// - On a phone the data card waits behind the "Numbers" button and opens as a sheet over the map; Close, Esc or
//   picking another view closes it. Wider screens show the data card all the time (layout.css, mobile.css).
import { onStateChange } from './state.js';

let card = null;
let button = null;

function setOpen(open) {
  card.classList.toggle('is-open', open);
  document.body.classList.toggle('numbers-open', open);
  button.setAttribute('aria-expanded', String(open));
}

// Opens or closes the phone's numbers sheet from elsewhere (the tour shows it on its county step).
export function setNumbersOpen(open) {
  if (card && button) {
    setOpen(open);
  }
}

function measureOpenArea() {
  const open = document.getElementById('map-open');
  if (!open) {
    return;
  }
  const area = open.getBoundingClientRect();
  const root = document.documentElement.style;
  root.setProperty('--open-top', `${Math.round(area.top)}px`);
  root.setProperty('--open-left', `${Math.round(area.left)}px`);
  root.setProperty('--open-right', `${Math.round(window.innerWidth - area.right)}px`);
  root.setProperty('--open-bottom', `${Math.round(window.innerHeight - area.bottom)}px`);
}

function followOpenArea() {
  measureOpenArea();
  if ('ResizeObserver' in window) {
    new ResizeObserver(measureOpenArea).observe(document.getElementById('map-open'));
  }
  window.addEventListener('resize', measureOpenArea);
}

export function setupShell() {
  followOpenArea();
  card = document.getElementById('data-card');
  button = document.getElementById('numbers-btn');
  if (!card || !button) {
    return;
  }
  button.addEventListener('click', () => {
    setOpen(!card.classList.contains('is-open'));
    if (card.classList.contains('is-open')) {
      document.getElementById('data-close').focus();
    }
  });
  document.getElementById('data-close').addEventListener('click', () => {
    setOpen(false);
    button.focus();
  });
  card.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && card.classList.contains('is-open')) {
      event.stopPropagation();
      setOpen(false);
      button.focus();
    }
  });
  onStateChange((s, changed) => {
    if (changed.topic || changed.view) {
      setOpen(false);
    }
  });
}
