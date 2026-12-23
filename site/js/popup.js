// The map pop-up, docked at the top left of the map as in the Esri dashboard. It can hold more than one feature: a click
// on a streamgage or well shows the site first and its county second, with "1 of 2" paging. Buttons: previous/next,
// collapse, close, and the "Zoom to" and "Pan to" actions. Wording of the site and county pop-ups is the web map's.
// On a narrow map (a phone) it is a bottom sheet instead, across the lower part of the map (dock side 'sheet', chosen
// by map-select.js): the same pop-up, with its own scroll.
import { icon, iconButton } from './icons.js';
import { isMissing } from './text.js';

let box = null;
let items = [];
let page = 0;
let handlers = {};
let returnFocus = null;
let open = false;
let unmount = null; // undoes item.mount() (stops the hydrograph charts) when the page changes or the pop-up closes
let hideTimer = 0;

const FADE_MS = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150;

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

// A point's list of lines: an array in the view file; on a feature found on the map, the same list written as text.
function lineList(lines) {
  if (Array.isArray(lines)) {
    return lines;
  }
  try {
    const parsed = JSON.parse(lines);
    return Array.isArray(parsed) ? parsed : [];
  } catch (error) {
    return isMissing(lines) ? [] : [String(lines)];
  }
}

// Pop-up body of a point of a "points" map view: its bold kind ("Condition report"), its lines of text, and its link
// (https only) with the link text the data gives (or the web address's host name).
export function pointContent(props) {
  const body = document.createDocumentFragment();
  if (!isMissing(props.kind_label)) {
    const first = document.createElement('div');
    const bold = document.createElement('b');
    bold.textContent = props.kind_label;
    first.append(bold);
    body.append(first);
  }
  const lines = lineList(props.lines).filter((line) => !isMissing(line));
  if (lines.length) {
    const block = document.createElement('div');
    lines.forEach((line, i) => {
      if (i) block.append(document.createElement('br'));
      block.append(String(line));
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
    link.textContent = isMissing(props.link_text) ? new URL(props.link).host : props.link_text;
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

function stopMounted() {
  if (unmount) {
    unmount();
    unmount = null;
  }
}

function render() {
  stopMounted();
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
  box.classList.toggle('popup-wide', Boolean(item.wide));
  box.setAttribute('aria-labelledby', 'popup-title');
  // Extra content that loads on its own (the hydrographs of a site), only while the body is shown.
  if (item.mount && !box.classList.contains('collapsed')) {
    unmount = item.mount(body);
  }
}

function showPage(index) {
  page = (index + items.length) % items.length;
  render();
}

// features: [{kind: 'gage' | 'well' | 'county', title, content(): Node, props, lngLat, wide, mount(body): undo}].
// options.focus: move the keyboard focus into the pop-up (after a search or "Use my location", so keyboard users land
// on it). options.returnFocus: where the focus goes back when the pop-up closes (otherwise the map).
// options.dock: { side: 'left' | 'right', width: px or null }, the top corner of the map it docks in and, when it must
// be narrower to stay clear of the place the reader clicked, its width.
export function openPopup(features, options = {}) {
  items = features.filter(Boolean);
  if (!items.length) {
    closePopup();
    return;
  }
  page = 0;
  returnFocus = options.returnFocus || null;
  // The pop-up and the selection tools above it move together (their container is docked left, right, or as a
  // bottom sheet).
  const dock = options.dock || {};
  const sheet = dock.side === 'sheet';
  box.parentElement.classList.toggle('dock-right', dock.side === 'right');
  box.parentElement.classList.toggle('sheet', sheet);
  box.style.width = dock.width && !sheet ? `${dock.width}px` : '';
  box.classList.remove('collapsed');
  render();
  fadeIn();
  if (options.focus) {
    box.focus();
  }
}

// The pop-up fades in and out over FADE_MS (at once when the reader asked for less motion).
function fadeIn() {
  clearTimeout(hideTimer);
  if (!open) {
    open = true;
    box.hidden = false;
    box.classList.remove('is-open');
    // Read the layout once so the browser starts the fade from transparent.
    void box.offsetWidth;
  }
  box.classList.add('is-open');
}

function fadeOut() {
  open = false;
  box.classList.remove('is-open');
  hideTimer = setTimeout(() => {
    box.hidden = true;
    box.replaceChildren();
    // The selection tools go back to the top corner once the sheet has faded.
    box.parentElement.classList.remove('sheet');
  }, FADE_MS);
}

// The height (px) the open pop-up covers at the bottom of the map when it is a bottom sheet, its selection tools
// included; 0 when it is docked in a top corner or closed.
export function sheetHeight() {
  const container = box && box.parentElement;
  return open && container.classList.contains('sheet') ? container.getBoundingClientRect().height : 0;
}

// While the pop-up is a bottom sheet, the map wrapper carries its height as --sheet-height, so map overlays near the
// bottom of the map (the Compare date labels) can stay above it.
function followSheetHeight(container) {
  const wrap = container.parentElement;
  const update = () => {
    const height = container.classList.contains('sheet') && !box.hidden ? container.offsetHeight : 0;
    wrap.style.setProperty('--sheet-height', `${height}px`);
  };
  if ('ResizeObserver' in window) {
    new ResizeObserver(update).observe(container);
  }
  new MutationObserver(update).observe(container, { attributes: true, attributeFilter: ['class'] });
  new MutationObserver(update).observe(box, { attributes: true, attributeFilter: ['hidden'] });
}

// Closes the pop-up; true when it was open. If the keyboard focus was in the pop-up, it goes back to where the user
// came from, so it never drops to the page itself.
export function closePopup() {
  if (!box || !open) {
    return false;
  }
  const hadFocus = box.contains(document.activeElement);
  stopMounted();
  fadeOut();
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

// container: where the pop-up goes. callbacks: onClose(), onZoomTo(item), onPanTo(item), and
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
  followSheetHeight(container);
}
