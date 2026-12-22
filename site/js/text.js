// Small text helpers shared by the panels, pop-ups and search.

// Escapes text before it goes into HTML. (The panel HTML from the pipeline is already escaped there and is inserted as
// is; this is only for values this page puts into its own HTML.)
export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// True for a value that should never reach the screen as text ("NaN", "null", "undefined", "None" or blank).
export function isMissing(value) {
  if (value === null || value === undefined) {
    return true;
  }
  if (typeof value === 'number') {
    return !Number.isFinite(value);
  }
  const text = String(value).trim();
  return text === '' || ['nan', 'null', 'undefined', 'none'].includes(text.toLowerCase());
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// "2026-12-01" -> {year: 2026, month: 11, day: 1}. Dates are read as plain calendar days, never through the browser's
// time zone, so a week never shifts to the day before.
export function parseDay(isoDay) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(isoDay || ''));
  if (!match) {
    return null;
  }
  return { year: Number(match[1]), month: Number(match[2]) - 1, day: Number(match[3]) };
}

// "2026-12-01" -> "Dec 1, 2026".
export function dayText(isoDay) {
  const d = parseDay(isoDay);
  return d ? `${MONTHS[d.month]} ${d.day}, ${d.year}` : '';
}

export function monthName(monthIndex) {
  return MONTHS[monthIndex];
}

// Numbers as the Dashboards chart showed them: grouping commas and at most one decimal.
const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
export function numberText(value) {
  return Number.isFinite(value) ? numberFormat.format(value) : '';
}
