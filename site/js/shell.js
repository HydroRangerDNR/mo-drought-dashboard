// The parts of the floating-card layout (1A) that need a script:
// - The open area of the map (#map-open, the part the cards leave free) is measured into the CSS variables --open-top,
//   --open-left, --open-right and --open-bottom (px from each edge of the map), so the map's buttons sit at its edges
//   on any screen, also on a phone where the cards' heights follow their text and a short screen lets the page scroll.
// - On a phone the data card waits behind the "Numbers" button and opens as a sheet over the map. Opened by the reader
//   it is a modal dialog: focus moves into it, the parts behind it are inert, and Close, Esc or picking another view
//   closes it and gives the focus back to the "Numbers" button. Wider screens show the data card all the time
//   (layout.css, mobile.css).
// - On a phone the story's takeaway (#take, with its statement links) moves to the top of the numbers sheet, where the
//   phone has room for it; on wider screens it stays in the story card.
import { onStateChange } from './state.js';

const PHONE = window.matchMedia('(max-width: 900px)');

let card = null;
let button = null;
let modal = false;

// The parts made inert while the sheet is a modal dialog, kept so that closing it frees exactly these.
let madeInert = [];

// Everything in the page except the sheet and what holds it: what the open sheet covers. The sheet sits inside the
// <main> landmark, so the siblings of each element on its way up to <body> are taken (the top bar with the topic
// pills and the skip link are outside <main>, the chart dock and the map inside it), not only the sheet's own
// siblings. Parts already inert for another reason are left alone, so closing the sheet does not free them.
function partsBehindSheet() {
  const parts = [];
  for (let el = card; el && el !== document.body; el = el.parentElement) {
    parts.push(...[...el.parentElement.children].filter((part) => part !== el && part.tagName !== 'SCRIPT'));
  }
  return parts.filter((part) => !part.inert);
}

function setOpen(open, asDialog = false) {
  const hadFocus = card.contains(document.activeElement);
  modal = open && asDialog;
  card.classList.toggle('is-open', open);
  document.body.classList.toggle('numbers-open', open);
  button.setAttribute('aria-expanded', String(open));
  if (modal) {
    card.setAttribute('role', 'dialog');
    card.setAttribute('aria-modal', 'true');
  } else {
    card.removeAttribute('role');
    card.removeAttribute('aria-modal');
  }
  madeInert.forEach((el) => { el.inert = false; });
  madeInert = modal ? partsBehindSheet() : [];
  madeInert.forEach((el) => { el.inert = true; });
  if (!open && hadFocus) {
    button.focus();
  }
}

// Opens or closes the phone's numbers sheet from elsewhere (the tour shows it on its county step, with its own
// caption in charge of the focus, so the sheet is not a modal dialog then).
export function setNumbersOpen(open) {
  if (card && button) {
    setOpen(open);
  }
}

function measureOpenArea() {
  const open = document.getElementById('map-open');
  const wrap = document.getElementById('map-wrap');
  if (!open || !wrap) {
    return;
  }
  const area = open.getBoundingClientRect();
  const map = wrap.getBoundingClientRect();
  const root = document.documentElement.style;
  root.setProperty('--open-top', `${Math.round(area.top - map.top)}px`);
  root.setProperty('--open-left', `${Math.round(area.left - map.left)}px`);
  root.setProperty('--open-right', `${Math.round(map.right - area.right)}px`);
  root.setProperty('--open-bottom', `${Math.round(map.bottom - area.bottom)}px`);
}

function followOpenArea() {
  measureOpenArea();
  if ('ResizeObserver' in window) {
    const watch = new ResizeObserver(measureOpenArea);
    watch.observe(document.getElementById('map-open'));
    watch.observe(document.getElementById('map-wrap'));
  }
  window.addEventListener('resize', measureOpenArea);
}

// The takeaway goes first in the numbers sheet on a phone and back above the map hint in the story card otherwise.
function placeTakeaway() {
  const take = document.getElementById('take');
  if (!take) {
    return;
  }
  if (PHONE.matches) {
    card.querySelector('.data-head').after(take);
  } else {
    document.getElementById('map-title').before(take);
  }
}

export function setupShell() {
  followOpenArea();
  card = document.getElementById('data-card');
  button = document.getElementById('numbers-btn');
  if (!card || !button) {
    return;
  }
  placeTakeaway();
  PHONE.addEventListener('change', () => {
    placeTakeaway();
    if (!PHONE.matches) {
      setOpen(false); // the wide layout shows the data card itself, so nothing may stay inert
    }
  });
  button.addEventListener('click', () => {
    setOpen(!card.classList.contains('is-open'), true);
    if (card.classList.contains('is-open')) {
      document.getElementById('data-close').focus();
    }
  });
  document.getElementById('data-close').addEventListener('click', () => setOpen(false));
  const closeByKey = (event) => {
    event.preventDefault();
    event.stopPropagation(); // the page's own Esc (keyboard.js) must not also act
    setOpen(false);
    button.focus();
  };
  // Esc on the sheet closes it. Listening on the card, not the page, lets a control inside it (the rare-plot
  // slider) use Esc first and stop it from closing the sheet.
  card.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && card.classList.contains('is-open') && !event.defaultPrevented) {
      closeByKey(event);
    }
  });
  // A click on the sheet's plain text drops the focus to the page; Esc must still close the dialog then.
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && modal && event.target === document.body && !event.defaultPrevented) {
      closeByKey(event);
    }
  }, true);
  onStateChange((s, changed) => {
    if (changed.topic || changed.view) {
      setOpen(false);
    }
  });
}
