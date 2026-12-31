// The buttons and bars on the map. The map runs under the floating cards, so these sit at the edges of the open area
// between them (map.css): the pop-up at the top left (or right); at the top right a small card of labeled buttons
// ("Zoom in", "Zoom out", "Whole state", and "Zoom to Boone County" and "Clear selection" while a county is picked;
// "My location" joins it, locate.js), with the feature modules' buttons under it; the scale bar at the bottom left
// (scale-bar.js) and the attribution along the bottom. Search is in the top bar and the playback in the chart dock.
import { iconButton } from './icons.js';

function addBox(parent, className) {
  const div = document.createElement('div');
  div.className = `map-ui ${className}`;
  parent.append(div);
  return div;
}

// A row of the control card: the icon and its words. `label` is the accessible name; it includes the words shown.
export function labeledButton(name, words, label = words) {
  const button = iconButton(name, label, 'map-btn map-row');
  const text = document.createElement('span');
  text.className = 'map-row-text';
  text.textContent = words;
  button.append(text);
  return button;
}

function zoomButtons(card, map, handlers, reducedMotion) {
  const zoomIn = labeledButton('plus', 'Zoom in');
  const zoomOut = labeledButton('minus', 'Zoom out');
  const whole = labeledButton('expand', 'Whole state');
  whole.classList.add('map-row-whole');
  const duration = reducedMotion ? 0 : 300;
  zoomIn.addEventListener('click', () => map.zoomIn({ duration }));
  zoomOut.addEventListener('click', () => map.zoomOut({ duration }));
  whole.addEventListener('click', handlers.wholeState);
  const update = () => {
    zoomIn.disabled = map.getZoom() >= map.getMaxZoom();
    zoomOut.disabled = map.getZoom() <= map.getMinZoom();
  };
  map.on('zoomend', update);
  update();
  zoomIn.classList.add('map-row-zoom');
  zoomOut.classList.add('map-row-zoom');
  card.append(zoomIn, zoomOut, whole);
}

// The attribution line of the Esri map: the basemap sources and the item credits, cut off with "..." until clicked.
const ATTRIBUTION = 'Esri | HERE | Garmin | USGS | EPA | NPS | Missouri Department of Natural Resources, Water '
  + 'Resources Center. Data: U.S. Drought Monitor, NOAA, National Weather Service, USGS, NASA SPoRT, PRISM Climate '
  + 'Group, U.S. Census Bureau.';

function attributionBar(parent) {
  const bar = addBox(parent, 'attribution');
  const text = document.createElement('button');
  text.type = 'button';
  text.className = 'attribution-text';
  text.textContent = ATTRIBUTION;
  text.title = ATTRIBUTION;
  text.setAttribute('aria-expanded', 'false');
  text.addEventListener('click', () => {
    const expanded = bar.classList.toggle('expanded');
    text.setAttribute('aria-expanded', String(expanded));
  });
  const powered = document.createElement('div');
  powered.className = 'attribution-powered';
  const link = document.createElement('a');
  link.href = 'https://www.esri.com';
  link.target = '_blank';
  link.rel = 'noopener';
  link.textContent = 'Esri';
  powered.append('Powered by ', link);
  bar.append(text, powered);
}

// Builds the control areas and returns the containers the other modules fill.
export function setupMapControls(wrap, map, handlers, options) {
  const topLeft = addBox(wrap, 'ui-top-left');
  const topRight = addBox(wrap, 'ui-top-right');
  const card = document.createElement('div');
  card.className = 'map-card shadow';
  card.setAttribute('role', 'group');
  card.setAttribute('aria-label', 'Map tools');
  topRight.append(card);
  zoomButtons(card, map, handlers, options.reducedMotion);
  const selTools = document.createElement('div');
  selTools.className = 'sel-tools';
  selTools.hidden = true;
  const zoomSel = labeledButton('zoomTo', 'Zoom to county');
  const clearSel = labeledButton('close', 'Clear selection');
  zoomSel.addEventListener('click', handlers.zoomToSelection);
  clearSel.addEventListener('click', handlers.clearSelection);
  selTools.append(zoomSel, clearSel);
  card.append(selTools);
  attributionBar(wrap);

  const tooltip = document.createElement('div');
  tooltip.className = 'hover-tip';
  tooltip.hidden = true;
  tooltip.setAttribute('aria-hidden', 'true');
  wrap.append(tooltip);

  return {
    topLeft,
    topRight,
    card,
    bottom: wrap,
    tooltip,
    // show: a county is picked; name: its name ("Boone County"), shown on the zoom button.
    showSelectionTools(show, name) {
      selTools.hidden = !show;
      const words = name ? `Zoom to ${name}` : 'Zoom to county';
      zoomSel.querySelector('.map-row-text').textContent = words;
      zoomSel.setAttribute('aria-label', words);
      zoomSel.title = words;
    },
  };
}
