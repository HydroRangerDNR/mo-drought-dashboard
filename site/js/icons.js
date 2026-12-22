// Outline icons for the map buttons and the pop-up (16 x 16 grid), drawn in the thin style of the Esri map widgets.
const PATHS = {
  search: 'M6.8 1.8a5 5 0 1 1 0 10 5 5 0 0 1 0-10zM10.4 10.4l4.3 4.3',
  plus: 'M8 2.5v11M2.5 8h11',
  minus: 'M2.5 8h11',
  close: 'M3.5 3.5l9 9M12.5 3.5l-9 9',
  left: 'M10 3L5 8l5 5',
  right: 'M6 3l5 5-5 5',
  up: 'M3.5 10.5L8 6l4.5 4.5',
  down: 'M3.5 5.5L8 10l4.5-4.5',
  list: 'M5.5 3.5h9M5.5 8h9M5.5 12.5h9M1.5 2.5h2v2h-2zM1.5 7h2v2h-2zM1.5 11.5h2v2h-2z',
  zoomTo: 'M6.5 1.8a4.7 4.7 0 1 1 0 9.4 4.7 4.7 0 0 1 0-9.4zM9.9 9.9l4.6 4.6M6.5 4.2v4.6M4.2 6.5h4.6',
  pan: 'M8 1.5v13M1.5 8h13M8 1.5L6.2 3.3M8 1.5l1.8 1.8M8 14.5l-1.8-1.8M8 14.5l1.8-1.8M1.5 8l1.8-1.8M1.5 8l1.8 1.8M14.5 8l-1.8-1.8M14.5 8l-1.8 1.8',
  selection: 'M1.5 1.5h2M5.5 1.5h2M9.5 1.5h2M13.5 1.5v2M13.5 5.5v2M1.5 3.5v2M1.5 7.5v2M1.5 11.5v2h2M5.5 13.5h2M5.5 5.5h9v9h-9zM7.5 8h5M7.5 10h5M7.5 12h5',
  locate: 'M8 1v2.2M8 12.8V15M1 8h2.2M12.8 8H15M8 3.2a4.8 4.8 0 1 1 0 9.6 4.8 4.8 0 0 1 0-9.6zM8 6.6a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8z',
  play: 'M4.5 2.5v11l9-5.5z',
  expand: 'M9.5 1.5h5v5M14.5 1.5l-5.5 5.5M6.5 14.5h-5v-5M1.5 14.5l5.5-5.5',
  pause: 'M4.5 2.5v11M11.5 2.5v11',
};

// An <svg> element for one icon, hidden from screen readers (the button around it carries the label). `name` is one
// of the icons above, or the path data of another 16 x 16 outline icon (feature modules draw their own this way).
export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', PATHS[name] || name);
  svg.append(path);
  return svg;
}

// A square map button with an icon and an accessible name (also shown as a tooltip).
export function iconButton(name, label, className = 'map-btn') {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = className;
  button.setAttribute('aria-label', label);
  button.title = label;
  button.append(icon(name));
  return button;
}
