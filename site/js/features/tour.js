// Walk me through it: a six-step guided tour for showing the dashboard in a meeting, from the statewide Drought Monitor
// to one county's drought plan phases (Howell County, the case the Water Resources Center walks through).
//
// Each step sets the real page state (topic, view, county, so the address bar shows it and the link is shareable),
// rings the part of the page it talks about, and says what that part shows in a small caption card with Back, Next
// and Done. Esc ends the tour, Left and Right Arrow move between steps. Done and Esc put the page back the way it was;
// if the reader picks something else on the page during the tour, the tour ends and leaves the page on that choice.
//
// The parts of the page are found by a list of places, first match wins: the floating cards of the 1A v4 layout
// (#story-card, #data-card, #dock, ...) and, while that layout is not on the page, the older rail panels. A step whose
// part is not on screen shows its caption without a ring.

import { icon } from '../icons.js';
import { setNumbersOpen } from '../shell.js';

const HOWELL = '29091';
const PHONE = window.matchMedia('(max-width: 600px)');
const RING_PAD = 6;     // px between the ringed part and the ring
const EDGE = 8;         // px the ring and the caption keep from the window edge
const GAP = 14;         // px between the ring and the caption beside it

// Lines from the views' own files (the tooltip lines), loaded when the tour starts: fips -> text.
let planLines = {};
let rareLines = {};

// The steps. `place` is the page state the step shows (county null is statewide); `parts` are the places to ring, in
// order of preference; `text()` returns the caption's sentences, worked out when the step opens.
const STEPS = [
  {
    place: { topic: 'Drought', view: 'dm', county: null },
    parts: ['#story-card', '#hero'],
    title: 'Drought in Missouri now',
    text: () => ['This is the U.S. Drought Monitor map, updated each Thursday. The headline gives the share of the '
      + 'state in moderate drought or worse.'],
  },
  {
    place: { topic: 'Drought', view: 'dm', county: null },
    parts: ['#dock', '#chart-box'],
    title: 'The past 12 months',
    text: () => ['The chart shows the share of the state in each drought category, week by week. Drag along it to put '
      + 'a past week on the map.', 'Each map has its own chart here, made for its data.'],
  },
  {
    place: { topic: 'Drought', view: 'plan', county: null },
    parts: ['#map-wrap', '#map'],
    title: 'Plan indices',
    text: () => ['Each county is colored by the phase of the 2023 Missouri Drought Mitigation and Response Plan '
      + 'that its primary indices point to.', 'It is a signal for planning. State officials declare phases, not '
      + 'this map.'],
  },
  {
    place: { topic: 'Drought', view: 'plan', county: HOWELL },
    parts: ['#data-card', '#nums'],
    // On a phone the data card waits behind the "Numbers" button; the step opens it so there is a card to ring.
    opensNumbers: true,
    title: 'Howell County',
    text: () => [
      'The card lists each primary index, its latest value and the phase it points to.',
      PHONE.matches ? 'Outside the tour, the Numbers button opens it.' : '',
      planLines[HOWELL] ? `Now: ${sentence(planLines[HOWELL])}` : '',
    ],
  },
  {
    place: { topic: 'Drought', view: 'plan', county: HOWELL },
    parts: ['#story-actions button', '#data-card', '#nums'],
    title: 'How does this work?',
    text: () => (howButton()
      ? ['This button opens the steps for this county, with its own numbers: each index looked up in the plan, '
        + 'then the middle phase taken.']
      : ['The plan lists, for each index, the values that point to each phase. The map takes the middle of a '
        + 'county\u2019s primary index phases, so one extreme index does not set the color by itself.']),
  },
  {
    place: { topic: 'Drought', view: 'rare', county: HOWELL },
    parts: ['#story-card', '#hero'],
    title: 'How rare is this',
    text: () => [
      'Each county\u2019s Palmer index for the latest month, ranked among the same month of every year on record.',
      rareLines[HOWELL] ? `Howell County: ${sentence(rareLines[HOWELL])}` : '',
      'Sources and dates for every map are in the menu, under Sources and data status.',
    ],
  },
];

// "Indices point to Phase 4 (Emergency) · 2 of 3 primary indices" -> "Indices point to Phase 4 (Emergency), 2 of 3
// primary indices." (the tooltip's dot reads oddly in a sentence).
function sentence(line) {
  const text = line.replace(/\s*\u00b7\s*/g, ', ').trim();
  return /[.!?]$/.test(text) ? text : `${text}.`;
}

function howButton() {
  return document.querySelector('#story-actions button');
}

// ------------------------------------------------------------------------------------------------ the tour's parts
let ctx = null;
let at = null;          // the step shown, or null when the tour is closed
let saved = null;       // the page state before the tour
let expected = null;    // the state the tour last set; any other state means the reader has taken over
let driving = false;    // true while the tour itself changes the page state
let lastFocus = null;   // where the focus was when the tour started
let frame = 0;          // the animation frame that keeps the ring on its part

const parts = {};       // the elements, made once in setup

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) {
    el.className = className;
  }
  if (text) {
    el.textContent = text;
  }
  return el;
}

function button(className, text, onClick) {
  const b = element('button', className, text);
  b.type = 'button';
  b.addEventListener('click', onClick);
  return b;
}

function startButton(extraClass) {
  const b = button(`tour-start ${extraClass}`, '', () => (at === null ? open() : close()));
  b.append(icon('play'), document.createTextNode('Walk me through it'));
  b.setAttribute('aria-expanded', 'false');
  return b;
}

function buildCaption() {
  parts.count = element('span', 'tour-count');
  parts.close = button('tour-close', 'Close', () => close());
  parts.close.setAttribute('aria-label', 'Close the tour');
  parts.title = element('h2', 'tour-title');
  parts.words = element('div', 'tour-words');
  parts.back = button('tour-back', 'Back', () => go(at - 1));
  parts.next = button('tour-next', 'Next', () => (at === STEPS.length - 1 ? close() : go(at + 1)));
  const top = element('div', 'tour-top');
  top.append(parts.count, parts.close);
  const live = element('div', 'tour-live');
  live.setAttribute('aria-live', 'polite');
  live.append(parts.title, parts.words);
  const nav = element('div', 'tour-nav');
  nav.append(parts.back, parts.next);
  parts.caption = element('section', 'tour-caption');
  parts.caption.setAttribute('role', 'dialog');
  parts.caption.setAttribute('aria-label', 'Walk me through it');
  parts.caption.hidden = true;
  parts.caption.append(top, live, nav);
  parts.ring = element('div', 'tour-ring');
  parts.ring.setAttribute('aria-hidden', 'true');
  parts.ring.hidden = true;
  document.body.append(parts.ring, parts.caption);
}

// The header button goes in the top bar's slot for small buttons; without that slot (the page before the 1A v4 top
// bar), in a small fixed holder of its own at the lower left.
function mountStart() {
  const slot = document.getElementById('topbar-actions');
  if (slot) {
    parts.start = startButton('tour-start-bar');
    slot.append(parts.start);
    return;
  }
  const holder = element('div', 'tour-holder');
  parts.start = startButton('tour-start-float');
  holder.append(parts.start);
  document.body.append(holder);
}

// Resolves once the styles are in (or failed to load), so nothing of the tour is shown unstyled in the page's flow
// and then jumps to its fixed place, which would count as a layout shift.
function addStyleSheet() {
  return new Promise((resolve) => {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = new URL('./tour.css', import.meta.url).href;
    link.addEventListener('load', resolve);
    link.addEventListener('error', resolve);
    document.head.append(link);
  });
}

// ------------------------------------------------------------------------------------------------ moving the page
function stateNow() {
  return { topic: ctx.state.topic, view: ctx.state.view, county: ctx.state.county };
}

function sameState(a, b) {
  return a && b && a.topic === b.topic && a.view === b.view && a.county === b.county;
}

function drive(place) {
  driving = true;
  ctx.state.set({ ...place, county: place.county || ctx.state.statewideCode });
  driving = false;
  expected = stateNow();
}

function go(n) {
  if (at === null || n < 0 || n >= STEPS.length) {
    return;
  }
  at = n;
  const step = STEPS[n];
  drive(step.place);
  parts.count.textContent = `Step ${n + 1} of ${STEPS.length}`;
  parts.title.textContent = step.title;
  parts.words.replaceChildren(...step.text().filter(Boolean).map((t) => element('p', '', t)));
  parts.back.disabled = n === 0;
  const last = n === STEPS.length - 1;
  parts.next.textContent = last ? 'Done' : 'Next';
  parts.caption.dataset.step = String(n + 1);
  // A disabled button loses the focus to the page; keep it in the caption.
  if (document.activeElement === parts.back && parts.back.disabled) {
    parts.next.focus({ preventScroll: true });
  }
  if (PHONE.matches) {
    setNumbersOpen(Boolean(step.opensNumbers));
  }
  revealPart();
  place();
}

// ------------------------------------------------------------------------------------------------ open and close
async function open() {
  if (at !== null) {
    return;
  }
  saved = stateNow();
  lastFocus = document.activeElement;
  // The Drought Monitor playback or a comparison would fight the steps over the map, so the tour takes it over.
  ctx.exclusive.claim(() => close(true));
  at = 0;
  document.body.classList.add('touring');
  parts.caption.hidden = false;
  parts.start.setAttribute('aria-expanded', 'true');
  go(0);
  parts.next.focus({ preventScroll: true });
  follow();
  // The lines come in after the first step is up; redraw the step that is showing once they are here.
  await loadLines();
  if (at !== null) {
    go(at);
  }
}

// Ends the tour. By default the page goes back to how it was; with keep, it stays on what the reader picked.
function close(keep = false) {
  if (at === null) {
    return;
  }
  at = null;
  cancelAnimationFrame(frame);
  document.body.classList.remove('touring');
  parts.caption.hidden = true;
  parts.ring.hidden = true;
  if (PHONE.matches) {
    setNumbersOpen(false);
  }
  parts.start.setAttribute('aria-expanded', 'false');
  ctx.exclusive.release();
  if (!keep && saved) {
    drive(saved);
  }
  saved = null;
  const back = lastFocus && document.contains(lastFocus) ? lastFocus : parts.start;
  if (!keep && back && back.focus) {
    back.focus({ preventScroll: true });
  }
}

async function loadLines() {
  const [plan, rare] = await Promise.all([ctx.data.optional('views/plan.json'), ctx.data.optional('views/rare.json')]);
  planLines = (plan && plan.hover) || {};
  rareLines = (rare && rare.hover) || {};
}

// ------------------------------------------------------------------------------------------------ ring and caption
// The first of the step's parts that is on the page and has a size.
function partNow() {
  for (const selector of STEPS[at].parts) {
    const el = document.querySelector(selector);
    if (el && !el.closest('[hidden]')) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        return el;
      }
    }
  }
  return null;
}

// On a page that scrolls (the older phone layout) the part may be below the fold: bring it up once per step.
function revealPart() {
  const el = partNow();
  if (!el) {
    return;
  }
  const r = el.getBoundingClientRect();
  if (r.bottom < 0 || r.top > roomBottom()) {
    el.scrollIntoView({ block: 'start', behavior: 'auto' });
  }
}

// The lowest y the ring may reach: above the caption on a phone, where the caption sits at the bottom.
function roomBottom() {
  if (PHONE.matches && !parts.caption.hidden) {
    return parts.caption.getBoundingClientRect().top - EDGE;
  }
  return window.innerHeight - EDGE;
}

// The ring's box: the part, padded, cut to the window (and to the room above the caption), or null when none shows.
function ringBox(el) {
  if (!el) {
    return null;
  }
  const r = el.getBoundingClientRect();
  // A panel whose content runs past its own box (the older phone layout) is ringed to the end of its content.
  const bottom = r.top + Math.max(r.height, el.scrollHeight);
  const box = {
    left: Math.max(EDGE, r.left - RING_PAD),
    top: Math.max(EDGE, r.top - RING_PAD),
    right: Math.min(window.innerWidth - EDGE, r.right + RING_PAD),
    bottom: Math.min(roomBottom(), bottom + RING_PAD),
  };
  return box.right - box.left > 12 && box.bottom - box.top > 12 ? box : null;
}

function overlap(a, b) {
  const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return w > 0 && h > 0 ? w * h : 0;
}

// Where the caption goes on a wide screen: beside the ring (right, left, below, above) or in a corner, whichever
// covers the least of the ring; the earlier choice wins a tie.
function captionSpot(box, width, height) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const clampX = (x) => Math.min(Math.max(EDGE, x), vw - width - EDGE);
  const clampY = (y) => Math.min(Math.max(EDGE, y), vh - height - EDGE);
  const corners = [[EDGE, vh - height - EDGE], [vw - width - EDGE, vh - height - EDGE],
    [vw - width - EDGE, EDGE], [EDGE, EDGE]];
  const beside = box ? [
    [box.right + GAP, clampY(box.top)],
    [box.left - GAP - width, clampY(box.top)],
    [clampX(box.left), box.bottom + GAP],
    [clampX(box.left), box.top - GAP - height],
  ] : [];
  const fits = ([x, y]) => x >= EDGE && y >= EDGE && x + width <= vw - EDGE && y + height <= vh - EDGE;
  const spots = [...beside.filter(fits), ...corners];
  let best = spots[0];
  let least = Infinity;
  spots.forEach(([x, y]) => {
    const covered = box ? overlap(box, { left: x, top: y, right: x + width, bottom: y + height }) : 0;
    if (covered < least) {
      least = covered;
      best = [x, y];
    }
  });
  return best;
}

function place() {
  if (at === null) {
    return;
  }
  const caption = parts.caption;
  caption.classList.toggle('tour-phone', PHONE.matches);
  const box = ringBox(partNow());
  parts.ring.hidden = !box;
  if (box) {
    Object.assign(parts.ring.style, {
      left: `${box.left}px`, top: `${box.top}px`,
      width: `${box.right - box.left}px`, height: `${box.bottom - box.top}px`,
    });
  }
  if (PHONE.matches) {
    // CSS sets it across the bottom of the screen.
    caption.style.left = '';
    caption.style.top = '';
    return;
  }
  const [x, y] = captionSpot(box, caption.offsetWidth, caption.offsetHeight);
  caption.style.left = `${Math.round(x)}px`;
  caption.style.top = `${Math.round(y)}px`;
}

// Panels change size as their data arrives and the map views redraw, so the ring follows its part each frame while
// the tour is open (only reading a few boxes; nothing is drawn unless something moved).
function follow() {
  let last = '';
  const tick = () => {
    if (at === null) {
      return;
    }
    const el = partNow();
    const r = el ? el.getBoundingClientRect() : null;
    const key = [r && [r.left, r.top, r.width, r.height], window.innerWidth, window.innerHeight,
      parts.caption.offsetHeight].join();
    if (key !== last) {
      last = key;
      place();
    }
    frame = requestAnimationFrame(tick);
  };
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(tick);
}

// ------------------------------------------------------------------------------------------------ keys
// Taken on the way down and stopped there, because the page's own Esc returns to statewide and its arrow keys step
// through the map views. A window that is open (a dialog) keeps its keys.
function onKey(event) {
  if (at === null || event.altKey || event.ctrlKey || event.metaKey || document.querySelector('dialog[open]')) {
    return;
  }
  const target = event.target;
  const typing = target instanceof HTMLElement
    && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
  const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
  if (event.key === 'Escape') {
    close();
  } else if (move && !typing) {
    if (!event.repeat) {
      go(at + move);
    }
  } else {
    return;
  }
  event.preventDefault();
  event.stopImmediatePropagation();
}

// ------------------------------------------------------------------------------------------------ hooks
export async function setup(moduleCtx) {
  ctx = moduleCtx;
  await addStyleSheet();
  buildCaption();
  mountStart();
  window.addEventListener('keydown', onKey, true);
  // A change the tour did not make (a click on the map, a view button, Back in the browser) means the reader has
  // taken over: the tour ends and the page stays where they put it.
  ctx.state.subscribe((now) => {
    if (at !== null && !driving && !sameState(now, expected)) {
      close(true);
    }
  });
  window.addEventListener('hashchange', () => {
    if (at !== null && !driving && !sameState(stateNow(), expected)) {
      close(true);
    }
  });
  window.addEventListener('resize', place);
  // For tests and for anyone driving the page from the console: the step shown (1 to 6), or 0 when closed.
  window.droughtTour = { step: () => (at === null ? 0 : at + 1), open, close: () => close() };
}

export function menuItems() {
  return [{ label: 'Walk me through it', onSelect: () => open() }];
}
