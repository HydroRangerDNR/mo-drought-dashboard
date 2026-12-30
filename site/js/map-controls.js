// The buttons and bars on the map. The map runs under the floating cards, so these sit at the edges of the open area
// between them (map.css): the pop-up at the top left (or right), the selection tools, "Use my location" and the
// feature modules' buttons at the top right, zoom in/out at the bottom right, the scale bar at the bottom left
// (scale-bar.js) and the attribution along the bottom. Search is in the top bar and the playback in the chart dock.
import { iconButton } from './icons.js';

function addBox(parent, className) {
  const div = document.createElement('div');
  div.className = `map-ui ${className}`;
  parent.append(div);
  return div;
}

function zoomButtons(parent, map, reducedMotion) {
  const box = addBox(parent, 'ui-zoom shadow');
  const zoomIn = iconButton('plus', 'Zoom in');
  const zoomOut = iconButton('minus', 'Zoom out');
  const duration = reducedMotion ? 0 : 300;
  zoomIn.addEventListener('click', () => map.zoomIn({ duration }));
  zoomOut.addEventListener('click', () => map.zoomOut({ duration }));
  const update = () => {
    zoomIn.disabled = map.getZoom() >= map.getMaxZoom();
    zoomOut.disabled = map.getZoom() <= map.getMinZoom();
  };
  map.on('zoomend', update);
  update();
  box.append(zoomIn, zoomOut);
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
  const selTools = document.createElement('div');
  selTools.className = 'sel-tools shadow';
  selTools.hidden = true;
  const zoomSel = iconButton('selection', 'Zoom to selection');
  const clearSel = iconButton('close', 'Clear selection');
  zoomSel.addEventListener('click', handlers.zoomToSelection);
  clearSel.addEventListener('click', handlers.clearSelection);
  selTools.append(zoomSel, clearSel);
  const topRight = addBox(wrap, 'ui-top-right');
  // In the tool column, not over the story card the pop-up corner sits on.
  topRight.append(selTools);
  zoomButtons(wrap, map, options.reducedMotion);
  attributionBar(wrap);

  const tooltip = document.createElement('div');
  tooltip.className = 'hover-tip';
  tooltip.hidden = true;
  tooltip.setAttribute('aria-hidden', 'true');
  wrap.append(tooltip);

  return {
    topLeft,
    topRight,
    bottom: wrap,
    tooltip,
    showSelectionTools(show) {
      selTools.hidden = !show;
    },
  };
}
