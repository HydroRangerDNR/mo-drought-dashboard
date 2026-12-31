"""The daily rain chart against its file and the card: the days it shows, the last day with 0.25 in or more, and the last 7
days adding up to the card's 7-day total."""
import datetime as dt
import re

MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def short(iso):
    return f'{MONTHS[int(iso[5:7]) - 1]} {int(iso[8:])}'


def cell(panel, label):
    """The value beside a label in a card's HTML."""
    found = re.search(rf'<td[^>]*>{label}[^<]*</td><td[^>]*>([^<]*)</td>', panel['nums_html'])
    return found.group(1) if found else None


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/r7.json'), fetch(base, 'panels.json')
    days = file['days']
    first = dt.date.fromisoformat(days[0])
    c.check('r7: 30 days in a row', days == [(first + dt.timedelta(n)).isoformat() for n in range(30)], days[:3])
    wrong, sums, state = [], [], [[] for _ in days]
    for fips, values in file['rain'].items():
        facts = lab.build('r7', fips)
        if facts['table']['rows'] != [[d, v] for d, v in zip(days, values)]:
            wrong.append((fips, 'the table differs from the file'))
        good = [d for d, v in zip(days, values) if v is not None and v >= 0.25]
        if (f' {short(good[-1])}' if good else '30 days') not in facts['title']:
            wrong.append((fips, facts['title'], good[-1:]))
        said = cell(panels[fips]['r7'], 'Last day with 0.25 in or more')
        if fips != '29000' and said != (short(good[-1]) if good else 'None in 30 days'):
            wrong.append((fips, 'the card says', said))
        card = cell(panels[fips]['r7'], 'Last 7 days')
        if card and card.endswith(' in') and None not in values[-7:] and abs(sum(values[-7:]) - float(card[:-3])) > 0.15:
            sums.append((fips, round(sum(values[-7:]), 2), card))
        if fips != '29000':
            for i, v in enumerate(values):
                state[i] += [v] if v is not None else []
    c.check('r7: the title and the card name the last day with 0.25 in or more', not wrong, wrong[:3])
    c.check("r7: the last 7 days add up to the card's 7-day total (0.15 in, in 95% of places)", len(sums) <= 6, sums[:4])
    off = [d for d, v, s in zip(days, file['rain']['29000'], state) if s and abs(v - sum(s) / len(s)) > 0.0101]
    c.check('r7: the statewide days are the mean of the counties', not off, off[:3])
