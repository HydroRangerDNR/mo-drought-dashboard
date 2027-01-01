// The story card's legend with each class's share (layout 1A, as in the approved mockup): one class per line, its
// share at the right ("D0 Abnormally dry ... 22%"), "No drought" included. The classes come from the view's legend
// (legend.json) and the shares from the class list in the numbers panel (panels.json), both written by the data
// pipeline. When the numbers list the shares of the legend's classes, the legend shows them and that list is hidden in
// the data card, so the classes are not listed twice; otherwise the legend is left exactly as the pipeline wrote it.
// (A county that is all one class has a list of that class alone, 100%.)
const SHARE = /^(.*\S)\s+(\d+(?:\.\d+)?%)$/;

function swatchOf(cell) {
  return [...cell.querySelectorAll('span')].find((span) => span.style.background || span.style.backgroundColor);
}

// The legend's classes: [{ label, swatch (the colored span) }], or null when the legend is not a row of swatches.
function legendClasses(legend) {
  const cells = [...legend.querySelectorAll('td')];
  const classes = cells.map((cell) => ({ label: cell.textContent.trim(), swatch: swatchOf(cell) }));
  return classes.length && classes.every((c) => c.label && c.swatch) ? classes : null;
}

const NO_DROUGHT = 'No drought';   // the one class a list may name that is not in the legend (the Drought Monitor's)

// The numbers panel's list of class shares: { table, shares: [{ label, share, swatch }] }, or null. Every line is one of
// the legend's classes or "No drought".
function shareList(nums, classes) {
  for (const table of nums.querySelectorAll('table')) {
    const cells = [...table.querySelectorAll('td')].filter((cell) => cell.textContent.trim());
    const shares = cells.map((cell) => {
      const found = SHARE.exec(cell.textContent.trim().replace(/\s+/g, ' '));
      return found && swatchOf(cell) ? { label: found[1], share: found[2], swatch: swatchOf(cell) } : null;
    });
    if (shares.length && shares.every((s) => s && (s.label === NO_DROUGHT || classes.some((c) => sameClass(c.label, s.label))))) {
      return { table, shares };
    }
  }
  return null;
}

// "D2 Severe drought" (legend) matches "D2 Severe drought" or "D2 Severe" (numbers); "No drought" only itself.
function sameClass(a, b) {
  const x = a.toLowerCase();
  const y = b.toLowerCase();
  return x === y || x.startsWith(`${y} `) || y.startsWith(`${x} `);
}

function row(swatch, label, share) {
  const tr = document.createElement('tr');
  const td = document.createElement('td');
  const mark = swatch.cloneNode(false);
  mark.className = 'legend-swatch';
  mark.removeAttribute('style');
  mark.style.background = swatch.style.background || swatch.style.backgroundColor;
  const name = document.createElement('span');
  name.className = 'legend-label';
  name.title = label; // the whole pipeline label, also where a phone shows it short
  // "D2 Severe drought": the last word in a span of its own, so a phone can show the short "D2 Severe".
  const tail = /^(D\d .+)( drought)$/.exec(label);
  if (tail) {
    const word = document.createElement('span');
    word.className = 'legend-tail';
    word.textContent = tail[2];
    name.append(tail[1], word);
  } else {
    name.textContent = label;
  }
  const value = document.createElement('b');
  value.className = 'legend-share';
  value.textContent = share;
  td.append(mark, name, value);
  tr.append(td);
  return tr;
}

// Called after the legend and numbers panels are drawn for a place and view.
export function mergeShares(legend, nums) {
  const classes = legendClasses(legend);
  const list = classes && shareList(nums, classes);
  if (!list) {
    return;
  }
  const rows = [];
  // Shares of classes the legend does not name ("No drought") come first, in the numbers' order.
  list.shares.filter((s) => !classes.some((c) => sameClass(c.label, s.label)))
    .forEach((s) => rows.push(row(s.swatch, s.label, s.share)));
  classes.forEach((c) => {
    const share = list.shares.find((s) => sameClass(c.label, s.label));
    rows.push(row(c.swatch, c.label, share ? share.share : '0%'));
  });
  const table = document.createElement('table');
  table.className = 'legend-list';
  const body = document.createElement('tbody');
  body.append(...rows);
  table.append(body);
  legend.querySelectorAll('table').forEach((t) => t.remove());
  legend.append(table);
  legend.classList.add('has-shares');
  list.table.classList.add('shares-in-legend');
}
