// County search: the magnifier button at the top right of the map opens a type-ahead box ("Find a county by name", the
// web map's search hint). Typing matches any part of a county name; Enter or a click selects the county and zooms to it.
// Periods, spaces and capitals do not matter, and "Saint"/"Sainte" match "St."/"Ste." ("st louis", "saint louis" and
// "de kalb" all work). Keyboard: Down/Up move through the list, Enter picks, Esc closes.
import { iconButton } from './icons.js';

let counties = [];
let onPick = null;
let wrap = null;
let box = null;
let input = null;
let list = null;
let toggle = null;
let matches = [];
let active = -1;

// "Ste. Genevieve County" -> "stegenevievecounty"; "Saint Louis" -> "stlouis".
function searchKey(text) {
  return text
    .toLowerCase()
    .replace(/\bsainte\b/g, 'ste')
    .replace(/\bsaint\b/g, 'st')
    .replace(/[.\s]+/g, '');
}

// Counties whose name contains what was typed; names that start with it come first.
function findMatches(text) {
  const wanted = searchKey(text);
  if (!wanted) {
    return [];
  }
  const found = counties.filter((c) => c.key.includes(wanted));
  const starts = found.filter((c) => c.key.startsWith(wanted));
  return [...starts, ...found.filter((c) => !c.key.startsWith(wanted))].slice(0, 12);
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
    none.textContent = 'No county found';
    list.append(none);
  }
  matches.forEach((county, i) => {
    const option = document.createElement('li');
    option.id = `search-option-${i}`;
    option.setAttribute('role', 'option');
    option.setAttribute('aria-selected', String(i === active));
    option.textContent = county.name;
    option.addEventListener('mousedown', (event) => event.preventDefault());
    option.addEventListener('click', () => pick(county));
    list.append(option);
  });
  list.hidden = false;
  input.setAttribute('aria-expanded', 'true');
  if (active >= 0) {
    input.setAttribute('aria-activedescendant', `search-option-${active}`);
    list.children[active].scrollIntoView({ block: 'nearest' });
  } else {
    input.removeAttribute('aria-activedescendant');
  }
}

// The pop-up of the chosen county takes the keyboard focus; closing it brings the focus back to the search button.
function pick(county) {
  closeSearch();
  onPick(county.fips, toggle);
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

// container: where the control goes. countyFeatures: counties.geojson features. pickCounty(fips, fromButton) selects a
// county.
export function setupSearch(container, countyFeatures, pickCounty) {
  counties = countyFeatures
    .map((f) => ({ fips: f.properties.fips, name: f.properties.county_name || '' }))
    .map((c) => ({ ...c, key: searchKey(c.name) }))
    .sort((a, b) => a.name.localeCompare(b.name));
  onPick = pickCounty;

  wrap = document.createElement('div');
  wrap.className = 'search shadow';
  box = document.createElement('div');
  box.className = 'search-box';
  box.hidden = true;
  input = document.createElement('input');
  input.type = 'text';
  input.className = 'search-input';
  input.placeholder = 'Find a county by name';
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-label', 'Find a county by name');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', 'search-list');
  list = document.createElement('ul');
  list.className = 'search-list';
  list.id = 'search-list';
  list.setAttribute('role', 'listbox');
  list.setAttribute('aria-label', 'Counties');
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
  input.addEventListener('input', () => {
    matches = findMatches(input.value);
    active = matches.length ? 0 : -1;
    renderList();
  });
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
