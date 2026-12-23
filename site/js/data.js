// Reads the files the data pipeline writes to data/ (see data/README.md). Each file is fetched once per page visit and
// kept, so switching back to a map view never downloads its shapes again.
import { FALLBACK_META } from './fallback-meta.js';

const loaded = new Map();

// "no-cache" asks the browser to check with the server before reusing a stored copy, so a page opened after the
// morning data run never shows yesterday's files.
export function loadJSON(path) {
  if (!loaded.has(path)) {
    const request = fetch(`data/${path}`, { cache: 'no-cache' }).then((response) => {
      if (!response.ok) {
        throw new Error(`data/${path}: ${response.status}`);
      }
      return response.json();
    });
    // A failed download is forgotten, so the next request for the same file tries again.
    request.catch(() => loaded.delete(path));
    loaded.set(path, request);
  }
  return loaded.get(path);
}

// True for a failed load that never reached the site (no connection, or the network failed), as opposed to an answer
// such as "404 not found": fetch() rejects with a TypeError only in the first case.
export function isConnectionError(error) {
  return error instanceof TypeError;
}

// Loads a file, or resolves to null (with a warning in the console) when it cannot be loaded, so that one missing file
// never stops the rest of the page from working.
export async function loadOptional(path) {
  try {
    return await loadJSON(path);
  } catch (error) {
    console.warn(`Could not load data/${path}; the parts that use it show their "no data" sentence.`, error);
    return null;
  }
}

// The files the header, sidebar and panels need. Each is loaded on its own: whatever arrives is drawn, and a missing
// meta.json is replaced by the built-in copy of its fixed parts. rail_lines.json (extra lines under the takeaway) is
// optional: without it there are no extra lines, and no warning. It is loaded with the others, so the takeaway is
// drawn once, with its lines, and does not grow a moment later.
export async function loadStartupData() {
  const [meta, places, panels, legend, railLines] = await Promise.all([
    ...['meta.json', 'places.json', 'panels.json', 'legend.json'].map(loadOptional),
    loadJSON('rail_lines.json').catch(() => null),
  ]);
  return {
    meta: { ...FALLBACK_META, ...(meta || {}) },
    places: places || {},
    panels: panels || {},
    legend: legend || {},
    railLines: railLines || {},
  };
}
