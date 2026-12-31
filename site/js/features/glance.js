// County at a glance: once a county is picked, a short block at the foot of the right card gives that county in six
// topics at once (Drought Monitor, soil moisture, 30-day rain, streams, wells and the rain outlook), each line with a
// small chip in the colors of that topic's own map, and each line a button that opens that map for the same county.
// The reader sees the whole picture for their county without stepping through the views one by one.
//
// Every value is read from the files the page already shows: the right card's numbers (panels.json, the same words
// the reader sees in each view), the legend colors (legend.json), the counties' Drought Monitor class
// (counties.geojson) and the streamgages and wells (gages.geojson, wells.geojson). Nothing is computed that the data
// does not hold; a value that is missing says "No reading".

const NO_READING = 'No reading';
const BELOW_NORMAL = /below normal/i;
const NOT_RANKED = 'Not ranked';
const EARTH_MILES = 3958.8;

let files = null;      // the loaded data files (see loadFiles)
let block = null;      // the <section> on screen, or null while statewide
let fallback = null;   // the fixed wrapper used when the page has no #data-extra slot

// ---------------------------------------------------------------------------------------------- reading the data

// The data files, each optional: a missing file leaves its lines at "No reading" instead of losing the block.
async function loadFiles(ctx) {
  const [panels, legend, counties, gages, wells] = await Promise.all(
    ['panels.json', 'legend.json', 'counties.geojson', 'gages.geojson', 'wells.geojson'].map((p) => ctx.data.optional(p)),
  );
  return {
    panels: panels || {},
    legend: legend || {},
    counties: new Map(((counties && counties.features) || []).map((f) => [f.properties.fips, f.properties])),
    gages: (gages && gages.features) || [],
    wells: (wells && wells.features) || [],
  };
}

// A panel's HTML as a document, so its rows can be read the way the reader sees them.
function panelDoc(fips, view) {
  const panel = (files.panels[fips] || {})[view];
  if (!panel || !panel.nums_html) {
    return null;
  }
  return new DOMParser().parseFromString(panel.nums_html, 'text/html');
}

const cleanText = (node) => (node ? node.textContent.replace(/\s+/g, ' ').trim() : '');

// The rows of a panel's tables that have a label and a value: [{ label, value }].
function panelRows(doc) {
  if (!doc) {
    return [];
  }
  return [...doc.querySelectorAll('tr')]
    .map((tr) => [...tr.children].map(cleanText))
    .filter((cells) => cells.length === 2 && cells[0])
    .map(([label, value]) => ({ label, value }));
}

// A value the pipeline marks as missing ("Not available", "No data", blank) counts as no reading.
function realValue(text) {
  return text && !/^(not available|no data|n\/a|none|null|nan|undefined)$/i.test(text.trim()) ? text.trim() : null;
}

// A map view's legend classes, in order: [{ color, label }], from its legend row (legend.json).
function legendClasses(view) {
  const html = files.legend[view];
  if (!html) {
    return [];
  }
  const doc = new DOMParser().parseFromString(html, 'text/html');
  return [...doc.querySelectorAll('td')].map((td) => {
    const swatch = td.querySelector('span');
    return { color: swatch ? swatch.style.backgroundColor : '', label: cleanText(td) };
  }).filter((c) => c.color && c.label);
}

// The top of a legend class's range: "Under 25%" 25, "25-50%" 50, "5th-10th" 10, "Driest 5%" 5, and "Over 150%" or
// "Wetter than 70th" (the open-ended top class) Infinity.
function classTop(label) {
  if (/^(over|wetter|more)/i.test(label)) {
    return Infinity;
  }
  const numbers = label.replace(/\(.*\)/, '').match(/\d+(\.\d+)?/g);
  return numbers ? Number(numbers[numbers.length - 1]) : NaN;
}

// The legend class a number falls in (at or under the class's top), or null.
function classForNumber(view, x) {
  if (!Number.isFinite(x)) {
    return null;
  }
  return legendClasses(view).find((c) => x <= classTop(c.label)) || null;
}

// The class whose label begins with the same two words as the value ("Likely wetter (50-60% ...)" is "Likely wetter
// (50%+)"); "Near normal" and "Equal chances" both mean the middle class.
function classForWords(view, value) {
  const words = value.toLowerCase().split(/[ (]+/).slice(0, 2).join(' ');
  return legendClasses(view).find((c) => c.label.toLowerCase().includes(words)) || null;
}

// The site classes (Much below normal ... Not ranked) and their colors, from meta.json.
function siteClassColor(ctx, name) {
  const found = (ctx.meta.site_classes || []).find((c) => c.label === name);
  return found ? found.color : null;
}

// ---------------------------------------------------------------------------------------------- the six lines
// Each line is { view, label, value, detail, title, chip }; chip is [{ color, share }] (shares of a whole) or [].

function droughtLine(fips) {
  const county = files.counties.get(fips);
  const doc = panelDoc(fips, 'dm');
  // The share of the county in each category, from the swatch cells under the bar: "D2 Severe drought 82%".
  const shares = doc ? [...doc.querySelectorAll('td')].map((td) => {
    const swatch = td.querySelector('span');
    const match = /^(.*?) (\d+(?:\.\d+)?)%$/.exec(cleanText(td));
    return swatch && match ? { label: match[1], share: Number(match[2]), color: swatch.style.backgroundColor } : null;
  }).filter(Boolean) : [];
  const line = { view: 'dm', label: 'Drought', chip: shares.map(({ color, share }) => ({ color, share: share / 100 })) };
  if (!county || !county.dm_cat) {
    return { ...line, value: NO_READING, detail: '', title: 'Drought Monitor: no reading for this county' };
  }
  const inDrought = shares.filter((s) => /^D[1-4] /.test(s.label)).reduce((sum, s) => sum + s.share, 0);
  const dry = shares.filter((s) => /^D0 /.test(s.label)).reduce((sum, s) => sum + s.share, 0);
  let detail = '';
  if (inDrought > 0) {
    detail = `${Math.round(inDrought)}% of the county in drought`;
  } else if (dry > 0) {
    detail = `${Math.round(dry)}% abnormally dry`;
  }
  return { ...line, value: county.dm_cat, detail, title: `${county.dm_date || 'U.S. Drought Monitor'}: ${county.dm_cat}` };
}

function soilLine(fips) {
  // The soil moisture row of the Drought Monitor card: "Soil moisture, 0-100 cm, Dec 28" / "5th-10th percentile".
  const row = panelRows(panelDoc(fips, 'dm')).find((r) => /^Soil moisture/i.test(r.label));
  const value = row ? realValue(row.value) : null;
  const line = { view: 'soil', label: 'Soil moisture', detail: '' };
  if (!value) {
    return { ...line, value: NO_READING, chip: [], title: 'Soil moisture: no reading for this county' };
  }
  // "5th-10th percentile" falls in the class whose range tops out at 10.
  const numbers = value.match(/\d+/g);
  const found = numbers ? classForNumber('soil', Number(numbers[numbers.length - 1])) : null;
  return { ...line, value, chip: found ? [{ color: found.color, share: 1 }] : [], title: `${row.label}: ${value}` };
}

function rainLine(fips) {
  const row = panelRows(panelDoc(fips, 'p30')).find((r) => /^Last 30 days/i.test(r.label));
  const value = row ? realValue(row.value) : null;
  const percent = value ? Number((/^(\d+(?:\.\d+)?)%/.exec(value) || [])[1]) : NaN;
  const line = { view: 'p30', label: '30-day rain', detail: '' };
  if (!Number.isFinite(percent)) {
    return { ...line, value: NO_READING, chip: [], title: '30-day rain: no county reading today' };
  }
  const found = classForNumber('p30', percent);
  return { ...line, value: `${value} of normal`, chip: found ? [{ color: found.color, share: 1 }] : [],
           title: `Rain, last 30 days: ${value} of normal` };
}

// Miles between two [longitude, latitude] points (great circle).
function miles([lon1, lat1], [lon2, lat2]) {
  const rad = Math.PI / 180;
  const a = Math.sin(((lat2 - lat1) * rad) / 2) ** 2
    + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2;
  return 2 * EARTH_MILES * Math.asin(Math.sqrt(a));
}

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

// Streamgages or wells: how many of the county's sites are below normal for the date; a county without one names the
// nearest site (from the county's center) and its class, so the line still says something about the area.
function sitesLine(ctx, fips, { view, label, sites, classKey, noun }) {
  const mine = sites.filter((f) => f.properties.fips === fips);
  const chipFor = (list) => {
    const counts = new Map();
    list.forEach((f) => counts.set(f.properties[classKey], (counts.get(f.properties[classKey]) || 0) + 1));
    return (ctx.meta.site_classes || []).filter((c) => counts.has(c.label))
      .map((c) => ({ color: c.color, share: counts.get(c.label) / list.length }));
  };
  if (mine.length) {
    const ranked = mine.filter((f) => f.properties[classKey] && f.properties[classKey] !== NOT_RANKED);
    const low = ranked.filter((f) => BELOW_NORMAL.test(f.properties[classKey])).length;
    const value = ranked.length ? `${low} of ${ranked.length} below normal` : NOT_RANKED;
    const detail = `${plural(mine.length, noun)} in the county${ranked.length < mine.length
      ? `, ${mine.length - ranked.length} not ranked` : ''}`;
    const names = mine.map((f) => `${f.properties.site_name}: ${f.properties[classKey] || NO_READING}`).join('; ');
    return { view, label, value, detail, chip: chipFor(mine), title: names };
  }
  const county = files.counties.get(fips);
  const nearest = county && sites.length ? sites
    .map((f) => ({ f, d: miles([county.cx, county.cy], f.geometry.coordinates) }))
    .sort((a, b) => a.d - b.d)[0] : null;
  if (!nearest) {
    return { view, label, value: NO_READING, detail: '', chip: [], title: `${label}: no reading` };
  }
  const p = nearest.f.properties;
  const cls = p[classKey] || NO_READING;
  const color = siteClassColor(ctx, p[classKey]);
  return {
    view, label, value: `No ${noun} in the county`,
    detail: `Nearest: ${p.site_name} (${p.county}), ${Math.round(nearest.d)} mi, ${cls.toLowerCase()}`,
    chip: color ? [{ color, share: 1 }] : [],
    nearest: true,
    title: `No ${noun} in the county. Nearest: ${p.site_name}, ${p.county} County, about ${Math.round(nearest.d)} miles `
      + `from the county's center: ${cls}`,
  };
}

function outlookLine(fips) {
  // The first row under "Precipitation, chance vs normal" of the outlook card is the 6-10 day outlook.
  const doc = panelDoc(fips, 'c610p');
  const heading = doc ? [...doc.querySelectorAll('div')].find((d) => /^Precipitation, chance/i.test(cleanText(d))) : null;
  let table = heading ? heading.nextElementSibling : null;
  while (table && table.tagName !== 'TABLE') {
    table = table.nextElementSibling;
  }
  const cells = table && table.querySelector('tr') ? [...table.querySelector('tr').children].map(cleanText) : [];
  const days = cells[0] || '';
  const value = realValue(cells[1] || '');
  const line = { view: 'c610p', label: days ? `Rain outlook, ${days}` : 'Rain outlook' };
  if (!value) {
    return { ...line, value: NO_READING, detail: '', chip: [], title: 'Precipitation outlook: no reading for this county' };
  }
  // "Likely wetter (50-60% chance of above normal)": the words in front, the chance under them.
  const match = /^(.*?)\s*\((.*)\)$/.exec(value);
  const found = classForWords('c610p', value);
  return { ...line, value: match ? match[1] : value, detail: match ? match[2] : '',
           chip: found ? [{ color: found.color, share: 1 }] : [], title: `Precipitation outlook, ${days}: ${value}` };
}

// The six lines for a county, in the order of the topics.
export function glanceLines(ctx, fips) {
  return [
    droughtLine(fips),
    soilLine(fips),
    rainLine(fips),
    sitesLine(ctx, fips, { view: 'flow', label: 'Streams', sites: files.gages, classKey: 'flow_class', noun: 'streamgage' }),
    sitesLine(ctx, fips, { view: 'wlvl', label: 'Wells', sites: files.wells, classKey: 'level_class', noun: 'well' }),
    outlookLine(fips),
  ];
}

// ---------------------------------------------------------------------------------------------- drawing

function element(tag, className, text) {
  const el = document.createElement(tag);
  if (className) {
    el.className = className;
  }
  if (text !== undefined) {
    el.textContent = text;
  }
  return el;
}

// A small bar in the map's own colors: the share of the county (or of its sites) in each class. An empty chip (no
// reading) is a dashed outline, so a missing value never looks like a pale class.
function chipFor(parts, nearest) {
  const chip = element('span', 'glance-chip');
  if (nearest) {
    chip.classList.add('is-nearest');   // a site outside the county: the color is lighter so it does not read as here
  }
  chip.setAttribute('aria-hidden', 'true');
  if (!parts.length) {
    chip.classList.add('is-empty');
    return chip;
  }
  parts.forEach(({ color, share }) => {
    const piece = element('i');
    piece.style.width = `${share * 100}%`;
    piece.style.background = color;
    chip.append(piece);
  });
  return chip;
}

const topicOf = (ctx, view) => ((ctx.meta.view_buttons || []).find((b) => b.key === view) || {}).topic;

function lineButton(ctx, line) {
  const button = element('button', 'glance-line');
  button.type = 'button';
  button.dataset.view = line.view;
  button.setAttribute('aria-pressed', String(ctx.state.view === line.view));
  button.title = line.title;
  const words = `${line.label}: ${line.value}${line.detail ? `, ${line.detail}` : ''}`;
  button.setAttribute('aria-label', `${words}. Show on the map`);
  const text = element('span', 'glance-text');
  text.append(element('span', 'glance-label', line.label), element('b', 'glance-value', line.value));
  if (line.detail) {
    text.append(element('span', 'glance-detail', line.detail));
  }
  button.append(chipFor(line.chip, line.nearest), text);
  if (line.value === NO_READING) {
    button.classList.add('is-missing');
  }
  // Same county, that topic's map: the reader keeps their place.
  button.addEventListener('click', () => {
    const topic = topicOf(ctx, line.view);
    if (topic) {
      ctx.state.set({ topic, view: line.view });
    }
  });
  return button;
}

function countyName(fips) {
  const county = files.counties.get(fips);
  return county ? county.county_name : 'This county';
}

function buildBlock(ctx, fips) {
  const name = countyName(fips);
  const lines = glanceLines(ctx, fips);
  const section = element('section', 'glance');
  section.id = 'county-glance';
  section.dataset.fips = fips;
  section.setAttribute('aria-label', `${name} at a glance`);
  const list = element('div', 'glance-lines');
  list.id = 'county-glance-lines';
  lines.forEach((line) => list.append(lineButton(ctx, line)));
  const toggle = element('button', 'glance-toggle');
  toggle.type = 'button';
  toggle.setAttribute('aria-controls', list.id);
  toggle.addEventListener('click', () => {
    openChoice = toggle.getAttribute('aria-expanded') !== 'true';
    applyCompact();
  });
  const head = element('div', 'glance-head');
  head.append(element('h3', 'glance-title', `${name} at a glance`), toggle);
  const summary = summaryLine(lines);
  summary.hidden = true;   // open until applyCompact says otherwise
  section.append(head, summary, list);
  return section;
}

// The one line shown while the block is folded: the six chips side by side and the Drought Monitor words, so the
// county's whole picture is still there at a glance.
function summaryLine(lines) {
  const summary = element('div', 'glance-summary');
  const chips = element('span', 'glance-summary-chips');
  lines.forEach((line) => chips.append(chipFor(line.chip, line.nearest)));
  summary.append(chips, element('span', 'glance-summary-text', `${lines[0].label}: ${lines[0].value}`));
  return summary;
}

// ---------------------------------------------------------------------------------------------- folding
// While the right card shows a block of the view on screen (How rare is this, the Better or worse lists), County at
// a glance folds to its one-line summary so that block keeps the room; the reader can open it again, and that choice
// holds until the view changes.
let openChoice = null;     // true or false once the reader used the toggle in this view, else null
let folding = null;        // the MutationObserver on #data-extra
let foldView = null;       // the view the choice was made in

function viewBlockShown(extra) {
  return [...extra.children].some((child) => child !== block && !child.hidden && child.childElementCount > 0);
}

function applyCompact() {
  if (!block) {
    return;
  }
  const extra = document.getElementById('data-extra');
  const compact = openChoice === null ? !!extra && block.parentNode === extra && viewBlockShown(extra) : !openChoice;
  const toggle = block.querySelector('.glance-toggle');
  const list = block.querySelector('.glance-lines');
  const summary = block.querySelector('.glance-summary');
  const lineHadFocus = list.contains(document.activeElement);
  // Only real changes are written, so the observer below is not woken by this function itself.
  if (list.hidden !== compact) {
    list.hidden = compact;
  }
  // Folding hides the focused line; keep keyboard focus in the block, on the toggle that opens it again.
  if (compact && lineHadFocus) {
    toggle.focus();
  }
  if (summary.hidden !== !compact) {
    summary.hidden = !compact;
  }
  const expanded = String(!compact);
  if (toggle.getAttribute('aria-expanded') !== expanded) {
    toggle.setAttribute('aria-expanded', expanded);
    toggle.textContent = compact ? 'Show all' : 'Show less';
  }
}

function watchSlot(ctx) {
  const extra = document.getElementById('data-extra');
  if (ctx.state.view !== foldView) {
    foldView = ctx.state.view;
    openChoice = null;
  }
  if (extra && !folding && 'MutationObserver' in window) {
    folding = new MutationObserver(applyCompact);
    folding.observe(extra, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
  }
  applyCompact();
}

// The right card's slot when the page has it; until then, a fixed box of the module's own (so the feature can be
// tried and tested on its own).
function slot() {
  const extra = document.getElementById('data-extra');
  if (extra) {
    if (fallback) {
      fallback.remove();
      fallback = null;
    }
    return extra;
  }
  if (!fallback) {
    fallback = element('div', 'glance-fallback');
    fallback.id = 'glance-fallback';
    document.body.append(fallback);
  }
  return fallback;
}

// ---------------------------------------------------------------------------------------------- keeping focus
// Every state change builds a new block, which removes the button the reader was on and drops keyboard focus to
// <body>. So the focused control is noted first ('toggle', or the line's view) and the same control in the new
// block gets focus back.
function focusedControl() {
  const active = document.activeElement;
  if (!block || !active || !block.contains(active)) {
    return null;
  }
  return active.classList.contains('glance-toggle') ? 'toggle' : active.dataset.view || null;
}

function restoreFocus(control) {
  if (!control || !block || !block.isConnected) {
    return;
  }
  const active = document.activeElement;
  if (active && active !== document.body && active.isConnected) {
    return;   // focus is still somewhere real: the reader has moved on
  }
  const line = control === 'toggle' ? null : block.querySelector(`.glance-line[data-view="${control}"]`);
  // While the block is folded its lines are hidden; the toggle that opens them is the nearest control.
  const target = line && !line.closest('[hidden]') ? line : block.querySelector('.glance-toggle');
  target.focus();
}

function render(ctx, focused = null) {
  const control = focusedControl() || focused;
  const fips = ctx.state.county;
  if (ctx.state.statewide || !files) {
    if (block) {
      block.remove();
      block = null;
    }
    if (fallback) {
      fallback.hidden = true;
    }
    return;
  }
  const next = buildBlock(ctx, fips);
  const parent = slot();
  if (block && block.parentNode) {
    block.replaceWith(next);
  }
  block = next;
  if (block.parentNode !== parent) {
    parent.append(block);
  }
  if (fallback) {
    fallback.hidden = false;
  }
  watchSlot(ctx);
  restoreFocus(control);
}

// The right card may redraw its own contents on the same change (and empty its slot), so the block is put back once
// that redraw is done.
function renderSoon(ctx) {
  const focused = focusedControl();   // noted now: the second render below may come after focus was lost
  render(ctx, focused);
  requestAnimationFrame(() => {
    if (block && !block.isConnected) {
      block = null;
      render(ctx, focused);
    } else if (block && document.getElementById('data-extra') && block.parentNode !== document.getElementById('data-extra')) {
      render(ctx, focused);
    }
  });
}

function addStyleSheet() {
  const link = document.createElement('link');
  link.rel = 'stylesheet';
  link.href = new URL('./glance.css', import.meta.url).href;
  document.head.append(link);
}

export async function setup(ctx) {
  addStyleSheet();
  files = await loadFiles(ctx);
  ctx.state.subscribe(() => renderSoon(ctx));
  // State changes from the address (Back, Forward, a pasted link) reach subscribe too; this covers a slot that the
  // page fills in after a hashchange of its own.
  window.addEventListener('hashchange', () => renderSoon(ctx));
  renderSoon(ctx);
}
