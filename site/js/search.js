// Search in the top bar: a type-ahead box with a magnifier button ("Find a county, stream, well or lake").
// It finds counties, streamgages, wells and lakes by name, listed in that order under the headings "Counties",
// "Streamgages", "Wells" and "Lakes" (the way to a lake's charts without a mouse). A match starts at the beginning of a
// word ("hink" finds Hinkson Creek, "saint" finds the St. and Ste. counties but not Stoddard). Periods, spaces and
// capitals do not matter, and "St."/"Saint" and "Ste."/"Sainte" are the same ("st louis", "saint louis" and "de kalb" all
// work). Enter or a click picks the highlighted result. Keyboard: Down/Up move through the list, Enter picks, Esc closes.
import { iconButton } from './icons.js';

const GROUPS = [
  { kind: 'county', heading: 'Counties', most: 8 },
  { kind: 'gage', heading: 'Streamgages', most: 6 },
  { kind: 'well', heading: 'Wells', most: 6 },
  { kind: 'lake', heading: 'Lakes', most: 6 },
];

let entries = []; // {kind, name, key, starts, fips | feature}
let handlers = null;
let wrap = null;
let box = null;
let input = null;
let list = null;
let toggle = null;
let matches = [];
let active = -1;

// "Ste. Genevieve County" -> "sainte genevieve county"; "St Louis" -> "saint louis".
function normalize(text) {
  return String(text)
    .toLowerCase()
    .replace(/\./g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b(ste|sainte)\b/g, 'sainte')
    .replace(/\b(st|saint)\b/g, 'saint');
}

// The name with its spaces removed, and the positions there where its words start ("de kalb" and "dekalb" match).
function prepare(name) {
  const words = normalize(name).split(' ');
  const starts = [];
  let at = 0;
  words.forEach((word) => {
    starts.push(at);
    at += word.length;
  });
  return { key: words.join(''), starts };
}

function entry(kind, name, extra) {
  return { kind, name, ...prepare(name), ...extra };
}

// The entries whose name has a word starting with what was typed, by group: names that start with it first.
function findMatches(text) {
  const wanted = normalize(text).replace(/ /g, '');
  if (!wanted) {
    return [];
  }
  return GROUPS.flatMap(({ kind, most }) => {
    const found = entries.filter((e) => e.kind === kind && e.starts.some((i) => e.key.startsWith(wanted, i)));
    const first = found.filter((e) => e.key.startsWith(wanted));
    return [...first, ...found.filter((e) => !e.key.startsWith(wanted))].slice(0, most);
  });
}

function option(match, i) {
  const item = document.createElement('li');
  item.id = `search-option-${i}`;
  item.setAttribute('role', 'option');
  item.setAttribute('aria-selected', String(i === active));
  item.textContent = match.name;
  item.addEventListener('mousedown', (event) => event.preventDefault());
  item.addEventListener('click', () => pick(match));
  return item;
}

function heading(text) {
  const item = document.createElement('li');
  item.className = 'search-group';
  item.setAttribute('role', 'presentation');
  item.textContent = text;
  return item;
}

function renderList() {
  list.replaceChildren();
  if (!input.value.trim()) {
    list.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    return;
  }
  if (!matches.length) {
    const none = document.createElement('li');
    none.className = 'search-none';
    none.textContent = 'Nothing found';
    list.append(none);
  }
  let lastKind = null;
  matches.forEach((match, i) => {
    if (match.kind !== lastKind) {
      list.append(heading(GROUPS.find((g) => g.kind === match.kind).heading));
      lastKind = match.kind;
    }
    list.append(option(match, i));
  });
  list.hidden = false;
  input.setAttribute('aria-expanded', 'true');
  if (active >= 0) {
    input.setAttribute('aria-activedescendant', `search-option-${active}`);
    document.getElementById(`search-option-${active}`).scrollIntoView({ block: 'nearest' });
  } else {
    input.removeAttribute('aria-activedescendant');
  }
}

// The pop-up of the chosen place takes the keyboard focus; closing it brings the focus back to the search button.
function pick(match) {
  closeSearch();
  if (match.kind === 'county') {
    handlers.pickCounty(match.fips, toggle);
  } else {
    handlers.pickSite(match.feature, match.kind, toggle);
  }
}

function refresh() {
  matches = findMatches(input.value);
  active = matches.length ? 0 : -1;
  renderList();
}

function onKey(event) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    if (matches.length) {
      const step = event.key === 'ArrowDown' ? 1 : -1;
      active = (active + step + matches.length) % matches.length;
      renderList();
    }
  } else if (event.key === 'Enter') {
    event.preventDefault();
    const choice = matches[active >= 0 ? active : 0];
    if (choice) {
      pick(choice);
    }
  } else if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    closeSearch();
    toggle.focus();
  }
}

export function openSearch() {
  if (!box) {
    return;
  }
  box.hidden = false;
  toggle.setAttribute('aria-expanded', 'true');
  input.focus();
  input.select();
}

export function closeSearch() {
  if (!box || box.hidden) {
    return false;
  }
  box.hidden = true;
  input.value = '';
  matches = [];
  active = -1;
  renderList();
  toggle.setAttribute('aria-expanded', 'false');
  return true;
}

// container: where the control goes. countyFeatures: counties.geojson features. sites: a promise of
// {gages, wells, lakes} (GeoJSON), added to the search when it arrives. callbacks: pickCounty(fips, fromButton) and
// pickSite(feature, kind, fromButton).
export function setupSearch(container, countyFeatures, sites, callbacks) {
  handlers = callbacks;
  entries = countyFeatures
    .map((f) => entry('county', f.properties.county_name || '', { fips: f.properties.fips }))
    .sort((a, b) => a.name.localeCompare(b.name));
  sites.then(({ gages, wells, lakes }) => {
    const nameOf = (f) => f.properties.site_name || f.properties.name;      // a lake is a point of its map view
    const add = (collection, kind) => (collection ? collection.features : [])
      .filter(nameOf)
      .map((f) => entry(kind, nameOf(f), { feature: f }))
      .sort((a, b) => a.name.localeCompare(b.name));
    entries = [...entries, ...add(gages, 'gage'), ...add(wells, 'well'), ...add(lakes, 'lake')];
    if (!box.hidden && input.value.trim()) {
      refresh();
    }
  });

  wrap = document.createElement('div');
  wrap.className = 'search shadow';
  box = document.createElement('div');
  box.className = 'search-box';
  box.hidden = true;
  input = document.createElement('input');
  input.type = 'text';
  input.className = 'search-input';
  input.placeholder = 'Find a county, stream, well or lake';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-label', 'Find a county, stream, well or lake');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', 'search-list');
  list = document.createElement('ul');
  list.className = 'search-list';
  list.id = 'search-list';
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', 'Places found');
  list.hidden = true;
  box.append(input, list);

  toggle = iconButton('search', 'Search');
  toggle.setAttribute('aria-expanded', 'false');
  toggle.setAttribute('aria-keyshortcuts', '/');
  toggle.addEventListener('click', () => {
    if (box.hidden) {
      openSearch();
    } else if (input.value.trim() && matches.length) {
      pick(matches[active >= 0 ? active : 0]);
    } else {
      closeSearch();
    }
  });
  // In the top bar the box is always shown (layout.css); a click into it opens the search as the button does.
  input.addEventListener('focus', () => {
    if (box.hidden) {
      box.hidden = false;
      toggle.setAttribute('aria-expanded', 'true');
    }
  });
  input.addEventListener('input', refresh);
  input.addEventListener('keydown', onKey);
  // Close when focus leaves the control (a click elsewhere, or Tab).
  wrap.addEventListener('focusout', (event) => {
    if (!wrap.contains(event.relatedTarget)) {
      closeSearch();
    }
  });
  wrap.append(box, toggle);
  container.append(wrap);
}
