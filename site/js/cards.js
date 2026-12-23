// Cards: the boxes the charts of a pop-up sit in (the hydrographs of a streamgage or well, and the cards that feature
// modules add, see features/README.md). Each card has a title, a line with units and dates, a one-line key when there
// is more than one series, and a gray placeholder until its chart is drawn. A source that fails or has no data puts a
// plain sentence in its card instead: never an empty box, never "NaN".
// Speed: a card draws its chart only once it is scrolled into view, so a pop-up with four charts draws the one or two
// on screen at once and the others as the reader scrolls to them. (The data itself may load earlier.)
import { HydroError } from './hydro-data.js';
import { isConnectionError } from './data.js';
import { isOffline, NEEDS_CONNECTION } from './connection.js';

export const UNKNOWN_FAILURE = 'This chart could not be drawn right now. Try again later.';

export function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

// The sentence for a failed load: the data loader's own wording when it has one, and "Needs a connection." when the
// load never reached the site for want of a connection.
export function failText(error) {
  if (error instanceof HydroError) {
    return error.message;
  }
  return isConnectionError(error) && isOffline() ? NEEDS_CONNECTION : UNKNOWN_FAILURE;
}

// A key entry: a short line ('line'), dashed line ('dash') or shaded box ('band') in the series' color, then its name.
function keyItem({ mark, color, text }) {
  const item = element('span', 'hydro-key-item');
  const sample = element('span', `hydro-key-${mark}`);
  sample.style.setProperty('--key-color', color);
  item.append(sample, text);
  return item;
}

// The cards of one pop-up page (or of the Expand window): draws each card's chart when it comes into view and removes
// every chart again when the page closes.
export class CardGroup {
  constructor() {
    this.alive = true;
    this.charts = [];
    this.waiting = new Map(); // card element -> draw function
    this.observer = 'IntersectionObserver' in window
      ? new IntersectionObserver((entries) => this.onSeen(entries), { rootMargin: '80px 0px' })
      : null;
  }

  onSeen(entries) {
    entries.forEach((entry) => {
      const draw = this.waiting.get(entry.target);
      if (entry.isIntersecting && draw) {
        this.waiting.delete(entry.target);
        this.observer.unobserve(entry.target);
        draw();
      }
    });
  }

  // Runs draw() once `el` is on screen (at once in a browser without IntersectionObserver).
  whenVisible(el, draw) {
    if (!this.alive) {
      return;
    }
    if (!this.observer) {
      draw();
      return;
    }
    this.waiting.set(el, draw);
    this.observer.observe(el);
  }

  add(chart) {
    if (this.alive) {
      this.charts.push(chart);
    } else {
      chart.destroy();
    }
  }

  destroy() {
    this.alive = false;
    if (this.observer) {
      this.observer.disconnect();
    }
    this.waiting.clear();
    this.charts.forEach((chart) => chart.destroy());
    this.charts = [];
  }
}

export class Card {
  // group: the CardGroup of the pop-up page the card is on.
  constructor(parent, title, group) {
    this.group = group;
    this.el = element('section', 'hydro-card');
    this.title = element('h3', 'hydro-title', title);
    this.sub = element('p', 'hydro-sub');
    this.key = element('p', 'hydro-key');
    this.plot = element('div', 'hydro-plot is-loading');
    this.plot.setAttribute('aria-busy', 'true');
    this.sub.hidden = true;
    this.key.hidden = true;
    this.el.append(this.title, this.sub, this.key, this.plot);
    parent.append(this.el);
  }

  setTitle(text) {
    this.title.textContent = text;
  }

  setSub(text) {
    this.sub.textContent = text;
    this.sub.hidden = !text;
  }

  setKey(items) {
    this.key.replaceChildren(...items.map(keyItem));
    this.key.hidden = items.length < 2;
  }

  note(text) {
    this.el.append(element('p', 'hydro-note', text));
  }

  // Placeholder states: "is-loading" (data on its way, a moving shimmer) or "is-pending" (waiting to come into view).
  setWaiting(pending) {
    this.plot.classList.toggle('is-pending', pending);
    this.plot.classList.toggle('is-loading', !pending);
    if (pending) {
      this.plot.removeAttribute('aria-busy');
    } else {
      this.plot.setAttribute('aria-busy', 'true');
    }
  }

  // The data is in: the chart is drawn when the card comes into view. Until then the placeholder stays, marked
  // "is-pending" rather than "is-loading".
  chart(config, label) {
    this.setWaiting(true);
    this.group.whenVisible(this.el, () => this.draw(config, label));
  }

  // Draws the chart now (the card is in view).
  draw(config, label) {
    const canvas = element('canvas');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', label);
    this.plot.classList.remove('is-pending', 'is-loading');
    this.plot.removeAttribute('aria-busy');
    this.plot.replaceChildren(canvas);
    this.group.add(new window.Chart(canvas, config));
  }

  message(text) {
    this.plot.classList.remove('is-loading', 'is-pending');
    this.plot.removeAttribute('aria-busy');
    this.plot.classList.add('is-message');
    this.plot.replaceChildren(element('p', 'hydro-msg', text));
  }

  // A card that only says something (for example, that gage height is not measured here): title and sentence.
  sentence(text) {
    this.plot.remove();
    this.sub.remove();
    this.key.remove();
    this.el.classList.add('is-sentence');
    this.el.append(element('p', 'hydro-msg', text));
  }

  // Custom content in place of a chart (a table, a list, a picture). The plot keeps no fixed height.
  content(node) {
    this.plot.classList.remove('is-loading', 'is-pending');
    this.plot.removeAttribute('aria-busy');
    this.plot.classList.add('is-content');
    this.plot.replaceChildren(node);
  }
}

// ------------------------------------------------------------------ cards described by feature modules
// Adds the cards a feature module describes (features/README.md, "popupCards") to `parent`. Nothing of a card is
// fetched or drawn before it comes into view: its chart(), render() or message is used then.
//   { title, subtitle, key: [{mark, color, text}], notes: [text], label,
//     chart: a Chart.js config, or a function (may be async) returning one, or returning a sentence (text) to show
//            instead (for example "No record for this lake yet."),
//     render: a function (may be async) returning an element to show in place of a chart,
//     message: a sentence to show in place of a chart }
export function addSpecCards(parent, specs, group) {
  specs.filter(Boolean).forEach((spec) => {
    const card = new Card(parent, spec.title || '', group);
    if (spec.subtitle) card.setSub(spec.subtitle);
    if (Array.isArray(spec.key)) card.setKey(spec.key);
    (spec.notes || []).forEach((text) => card.note(text));
    if (spec.message) {
      card.message(spec.message);
      return;
    }
    card.setWaiting(true);
    group.whenVisible(card.el, async () => {
      card.setWaiting(false);
      try {
        if (typeof spec.render === 'function') {
          const node = await spec.render();
          if (group.alive) card.content(node);
          return;
        }
        const made = typeof spec.chart === 'function' ? await spec.chart() : spec.chart;
        if (!group.alive) return;
        if (!made || typeof made === 'string') {
          card.message(made || UNKNOWN_FAILURE);
          return;
        }
        card.draw(made, spec.label || spec.title || '');
      } catch (error) {
        console.warn(`The card "${spec.title}" could not be drawn.`, error);
        if (group.alive) card.message(failText(error));
      }
    });
  });
}
