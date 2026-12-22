// The map pop-up, docked at the top left of the map as in the Esri dashboard. It can hold more than one feature: a click
// on a streamgage or well shows the site first and its county second, with "1 of 2" paging. Buttons: previous/next,
// collapse, close, and the "Zoom to" and "Pan to" actions. Wording of the site and county pop-ups is the web map's.
import { icon, iconButton } from './icons.js';
import { isMissing } from './text.js';

let box = null;
let items = [];
let page = 0;
let handlers = {};
let returnFocus = null;

const HEX_COLOR = /^#[0-9a-f]{3,8}$/i;

function textDiv(text, className) {
  const div = document.createElement('div');
  if (className) div.className = className;
  div.textContent = text;
  return div;
}

// Pop-up body of a streamgage or well: "<b>Streamgage</b> in Boone County", its lines, and the USGS link.
export function siteContent(props, kind) {
  const body = document.createDocumentFragment();
  const first = document.createElement('div');
  const bold = document.createElement('b');
  bold.textContent = kind === 'gage' ? 'Streamgage' : 'Monitoring well';
  first.append(bold);
  if (!isMissing(props.county)) {
    first.append(` in ${props.county} County`);
  }
  body.append(first);
  const lines = (kind === 'gage' ? ['line1', 'line2', 'line3'] : ['line1', 'line2'])
    .map((key) => props[key])
    .filter((line) => !isMissing(line));
  if (lines.length) {
    const block = document.createElement('div');
    lines.forEach((line, i) => {
      if (i) block.append(document.createElement('br'));
      block.append(line);
    });
    body.append(block);
  }
  if (/^https:\/\//.test(props.link || '')) {
    const linkRow = document.createElement('div');
    linkRow.style.marginTop = '4px';
    const link = document.createElement('a');
    link.href = props.link;
    link.target = '_blank';
    link.rel = 'noopener';
    link.textContent = 'U.S. Geological Survey page for this site';
    linkRow.append(link);
    body.append(linkRow);
  }
  return body;
}

// A small square of a county's Drought Monitor color followed by the category name (pop-up and hover tooltip).
export function categoryLine(props, className) {
  const line = document.createElement('div');
  if (className) line.className = className;
  const swatch = document.createElement('span');
  swatch.className = 'popup-swatch';
  swatch.style.background = HEX_COLOR.test(props.dm_color || '') ? props.dm_color : '#FFFFFF';
  line.append(swatch, isMissing(props.dm_cat) ? 'Not available' : props.dm_cat);
  return line;
}

// Pop-up body of a county: a swatch of its Drought Monitor color beside the bold category, and the map date in gray.
export function countyContent(props) {
  const body = document.createDocumentFragment();
  const cat = categoryLine(props, 'popup-cat');
  body.append(cat);
  if (!isMissing(props.dm_date)) {
    body.append(textDiv(props.dm_date, 'popup-date'));
  }
  return body;
}

function navBar() {
  const nav = document.createElement('div');
  nav.className = 'popup-nav';
  const previous = iconButton('left', 'Previous feature');
  const next = iconButton('right', 'Next feature');
  previous.addEventListener('click', () => showPage(page - 1));
  next.addEventListener('click', () => showPage(page + 1));
  const count = document.createElement('div');
  count.className = 'popup-count';
  count.append(icon('list'), textDiv(`${page + 1} of ${items.length}`));
  count.setAttribute('aria-live', 'polite');
  nav.append(previous, next, count);
  return nav;
}

function headRow(item) {
  const head = document.createElement('div');
  head.className = 'popup-head';
  const title = textDiv(item.title, 'popup-title');
  title.id = 'popup-title';
  const collapse = iconButton(box.classList.contains('collapsed') ? 'down' : 'up',
    box.classList.contains('collapsed') ? 'Expand' : 'Collapse');
  collapse.setAttribute('aria-expanded', String(!box.classList.contains('collapsed')));
  collapse.addEventListener('click', () => {
    box.classList.toggle('collapsed');
    render();
    box.querySelector('.popup-head .map-btn').focus();
  });
  const close = iconButton('close', 'Close');
  close.addEventListener('click', () => closePopup());
  head.append(title, collapse, close);
  return head;
}

function actionRow(item) {
  const row = document.createElement('div');
  row.className = 'popup-actions';
  const zoomTo = iconButton('zoomTo', 'Zoom to');
  const panTo = iconButton('pan', 'Pan to');
  zoomTo.addEventListener('click', () => handlers.onZoomTo(item));
  panTo.addEventListener('click', () => handlers.onPanTo(item));
  row.append(zoomTo, panTo);
  return row;
}

function render() {
  const item = items[page];
  const parts = [];
  if (items.length > 1) {
    parts.push(navBar());
  }
  parts.push(headRow(item), actionRow(item));
  const body = document.createElement('div');
  body.className = 'popup-body';
  body.append(item.content());
  parts.push(body);
  box.replaceChildren(...parts);
  box.setAttribute('aria-labelledby', 'popup-title');
}

function showPage(index) {
  page = (index + items.length) % items.length;
  render();
  handlers.onShow(items[page]);
}

// features: [{kind: 'gage' | 'well' | 'county', title, content(): Node, props, lngLat}].
// options.focus: move the keyboard focus into the pop-up (after a search or "Use my location", so keyboard users land
// on it). options.returnFocus: where the focus goes back when the pop-up closes (otherwise the map).
export function openPopup(features, options = {}) {
  items = features.filter(Boolean);
  if (!items.length) {
    closePopup();
    return;
  }
  page = 0;
  returnFocus = options.returnFocus || null;
  box.classList.remove('collapsed');
  box.hidden = false;
  render();
  handlers.onShow(items[0]);
  if (options.focus) {
    box.focus();
  }
}

// Closes the pop-up; true when it was open. If the keyboard focus was in the pop-up, it goes back to where the user
// came from, so it never drops to the page itself.
export function closePopup() {
  if (!box || box.hidden) {
    return false;
  }
  const hadFocus = box.contains(document.activeElement);
  box.hidden = true;
  items = [];
  handlers.onClose();
  if (hadFocus) {
    const target = returnFocus && returnFocus.isConnected ? returnFocus : handlers.fallbackFocus();
    target.focus();
  }
  return true;
}

// The counties shown in the open pop-up (to keep it open when one of them becomes the selected place).
export function popupFips() {
  return items.filter((item) => item.kind === 'county').map((item) => item.props.fips);
}

// The pop-up's box on the page, or null when it is closed (the map keeps the selected county clear of it).
export function popupRect() {
  return box && !box.hidden ? box.getBoundingClientRect() : null;
}

// container: where the pop-up goes. callbacks: onShow(item), onClose(), onZoomTo(item), onPanTo(item), and
// fallbackFocus() (the element that gets the focus back when the pop-up closes).
export function setupPopup(container, callbacks) {
  handlers = callbacks;
  box = document.createElement('section');
  box.className = 'popup shadow';
  box.hidden = true;
  box.tabIndex = -1;
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-modal', 'false');
  container.append(box);
}
