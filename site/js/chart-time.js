// The date axis of the bottom chart: it counts days (a "day number" is days since 1970-01-01, UTC), so a bar covers its
// period from the period's first day to the next period's, and labels sit at the true start of each month or year.
// Used by chart-panel.js and by the view charts in js/dock/.
import { parseDay, monthName } from './text.js';

export const DAY_MS = 24 * 60 * 60 * 1000;

// A monthly date axis needs about this many pixels per month for its labels; narrower, it labels every other month.
const MONTH_PX = 44;

export function dayNumber(isoDay) {
  const d = parseDay(isoDay);
  return d ? Date.UTC(d.year, d.month, d.day) / DAY_MS : NaN;
}

// The first day after a period that starts on `day` (a day number).
export function periodEnd(day, x) {
  if (x === 'week') {
    return day + 7;
  }
  const d = new Date(day * DAY_MS);
  const next = x === 'year'
    ? Date.UTC(d.getUTCFullYear() + 1, 0, 1)
    : Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1);
  return next / DAY_MS;
}

// A mark's date as a day number: "1954", "1954-06" or "1954-06-15". An end date given as a year or a month means the
// end of that year or month, so {"from": "1953", "to": "1956"} shades 1953 through 1956.
export function markDay(text, isEnd) {
  const m = /^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/.exec(String(text || ''));
  if (!m) {
    return NaN;
  }
  const year = Number(m[1]);
  const month = m[2] ? Number(m[2]) - 1 : null;
  const day = m[3] ? Number(m[3]) : null;
  if (!isEnd) {
    return Date.UTC(year, month ?? 0, day ?? 1) / DAY_MS;
  }
  if (day !== null) {
    return Date.UTC(year, month, day) / DAY_MS + 1;
  }
  return (month !== null ? Date.UTC(year, month + 1, 1) : Date.UTC(year + 1, 0, 1)) / DAY_MS;
}

// Ticks at the first day of every month (step 1), or of every other month (step 2: Jan, Mar, May, ...), between first
// and last (day numbers).
export function monthTicks(first, last, step) {
  const ticks = [];
  const start = new Date(first * DAY_MS);
  let year = start.getUTCFullYear();
  let month = start.getUTCMonth() + 1;
  for (;;) {
    if (month > 11) {
      year += 1;
      month -= 12;
    }
    const day = Date.UTC(year, month, 1) / DAY_MS;
    if (day > last) {
      return ticks;
    }
    if (month % step === 0) {
      ticks.push({ value: day });
    }
    month += 1;
  }
}

// Ticks on January 1 every `step` years (years divisible by the step: 1900, 1920, ...).
export function yearTicks(first, last, step) {
  const ticks = [];
  const firstYear = new Date(first * DAY_MS).getUTCFullYear();
  for (let year = Math.ceil(firstYear / step) * step; ; year += step) {
    const day = Date.UTC(year, 0, 1) / DAY_MS;
    if (day > last) {
      return ticks;
    }
    if (day >= first) {
      ticks.push({ value: day });
    }
  }
}

// Up to about two and a half years: every month, or every other month where months are too narrow for a label. Longer:
// whole years, every 1, 2 or 5 years, or every decade or two for a record back to 1895, whichever leaves about 40 px
// per label.
const YEAR_STEPS = [1, 2, 5, 10, 20, 50];
const LABEL_PX = 40;

export function isMultiYear(first, last) {
  return (last - first) / 365.25 > 2.5;
}

export function dateTicks(first, last, width) {
  if (!isMultiYear(first, last)) {
    const months = (last - first) / 30.44;
    return monthTicks(first, last, width / months >= MONTH_PX ? 1 : 2);
  }
  const years = (last - first) / 365.25;
  const fit = Math.max(1, Math.floor(width / LABEL_PX));
  const step = YEAR_STEPS.find((s) => years / s <= fit) || YEAR_STEPS[YEAR_STEPS.length - 1];
  return yearTicks(first, last, step);
}

// "Jan 2026" at January and on the first label (so the axis always names its year), the short month name elsewhere;
// just the year on a multi-year axis.
export function dateLabel(day, multiYear, isFirst) {
  const date = new Date(day * DAY_MS);
  if (multiYear) {
    return String(date.getUTCFullYear());
  }
  const month = monthName(date.getUTCMonth());
  return date.getUTCMonth() === 0 || isFirst ? `${month} ${date.getUTCFullYear()}` : month;
}
