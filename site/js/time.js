// Dates and times for the hydrographs. Live readings come as moments in UTC and are shown in Missouri time (Central);
// daily records are plain calendar days.
const ZONE = 'America/Chicago';
const DAY_MS = 24 * 60 * 60 * 1000;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const partsFormat = new Intl.DateTimeFormat('en-US', {
  timeZone: ZONE, year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', hourCycle: 'h23',
});
const clockFormat = new Intl.DateTimeFormat('en-US', { timeZone: ZONE, hour: 'numeric', minute: '2-digit' });

function centralParts(ms) {
  const parts = {};
  partsFormat.formatToParts(new Date(ms)).forEach((p) => { parts[p.type] = Number(p.value); });
  return parts;
}

// "Dec 18" for a moment, in Central time.
export function dayText(ms) {
  const p = centralParts(ms);
  return `${MONTHS[p.month - 1]} ${p.day}`;
}

// "Dec 18, 3:15 PM" for a moment, in Central time.
export function momentText(ms) {
  return `${dayText(ms)}, ${clockFormat.format(new Date(ms))}`;
}

// Midnights (Central time) from the day after start through end, for the ticks of a few-days axis.
export function centralMidnights(start, end) {
  const out = [];
  const first = centralParts(start);
  // Start at 6 AM UTC of the first local day (midnight CST); one hour earlier during daylight time.
  for (let day = Date.UTC(first.year, first.month - 1, first.day) + DAY_MS; ; day += DAY_MS) {
    let midnight = day + 6 * 60 * 60 * 1000;
    if (centralParts(midnight).hour === 1) {
      midnight -= 60 * 60 * 1000;
    }
    if (midnight > end) {
      return out;
    }
    out.push(midnight);
  }
}

// ------------------------------------------------------------------ calendar days
// "2026-03-05" -> milliseconds of that day at 00:00 UTC (a plain day number, no time zone involved).
function dayStart(isoDay) {
  const [y, m, d] = String(isoDay).split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

// Day i of a daily record that starts on isoDay, in milliseconds.
export function dayOf(isoDay, i, stepDays = 1) {
  return dayStart(isoDay) + i * stepDays * DAY_MS;
}

// "Mar 5, 2026" for a calendar day in milliseconds.
export function calendarText(ms) {
  const d = new Date(ms);
  return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}, ${d.getUTCFullYear()}`;
}

// "Nov 2015" for a calendar day in milliseconds.
export function monthYearText(ms) {
  const d = new Date(ms);
  return `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
}

// First days of months (every `every` months) between start and end, for the ticks of a long axis.
export function monthStarts(start, end, every = 1) {
  const out = [];
  const d = new Date(start);
  let year = d.getUTCFullYear();
  let month = d.getUTCMonth() + 1;
  for (;;) {
    if (month > 11) {
      year += Math.floor(month / 12);
      month %= 12;
    }
    const ms = Date.UTC(year, month, 1);
    if (ms > end) {
      return out;
    }
    if (month % every === 0) {
      out.push(ms);
    }
    month += 1;
  }
}

// "Jan" for a month start, "2026" for January when withYear is set.
export function monthLabel(ms, withYear = true) {
  const d = new Date(ms);
  return d.getUTCMonth() === 0 && withYear ? String(d.getUTCFullYear()) : MONTHS[d.getUTCMonth()];
}

export const DAY = DAY_MS;
