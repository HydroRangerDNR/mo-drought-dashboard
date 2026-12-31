"""The daily rain chart against its file and the card: the days it shows, the last day with 0.25 in or more, and the last 7
days adding up to the card's 7-day total."""
import datetime as dt
import re

MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def short(iso):
    return f'{MONTHS[int(iso[5:7]) - 1]} {int(iso[8:])}'


def next_day(iso):
    return (dt.date.fromisoformat(iso) + dt.timedelta(1)).isoformat()


def cell(panel, label):
    """The value beside a label in a card's HTML."""
    found = re.search(rf'<td[^>]*>{label}[^<]*</td><td[^>]*>([^<]*)</td>', panel['nums_html'])
    return found.group(1) if found else None


def same_morning(base):
    """Whether the cards' rain totals and the daily files end on the same morning. When one of the two services is late
    they do not, for a day or more, and their numbers cannot be compared; the 120-day chart then gets no card numbers
    (pipeline/tests/test_dock_rain.py checks that this is so for no other reason)."""
    from ui_dock import fetch
    return bool(fetch(base, 'dock/d120.json')['cards'])


def says_no_data(c, lab, view):
    """Without a file from the source, every place gets a sentence instead of a chart."""
    c.check(f'{view}: no data today, and the chart says so', all(lab.build(view, f).get('empty') for f in ('29000', '29027')))


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/r7.json'), fetch(base, 'panels.json')
    days = file['days']
    if not days:
        return says_no_data(c, lab, 'r7')
    first = dt.date.fromisoformat(days[0])
    c.check('r7: 30 days in a row', days == [(first + dt.timedelta(n)).isoformat() for n in range(30)], days[:3])
    wrong, sums, state = [], [], [[] for _ in days]
    for fips, values in file['rain'].items():
        if all(v is None for v in values):
            continue
        facts = lab.build('r7', fips)
        if facts['table']['rows'] != [[d, v] for d, v in zip(days, values)]:
            wrong.append((fips, 'the table differs from the file'))
        good = [d for d, v in zip(days, values) if v is not None and v >= 0.25]
        date, sure = file['good'].get(fips) or (None, False)
        if good and (date != good[-1] or sure != (None not in values[days.index(date):])) or not good and date and date >= days[0]:
            wrong.append((fips, 'the last good rain', date, sure, good[-1:]))
        week = [v for v in values[-7:] if v is not None]
        if good and good[-1] in days[-7:]:
            wettest = short(days[-7:][values[-7:].index(max(week))])
            expected = [f' {sum(1 for v in week if v >= 0.01)} of the last 7 days ', f'on {wettest} ({max(week):.2f} in']
        elif date:
            gone = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(date)).days
            expected = [f' {short(date)}'] + ([f'{gone} days'] if sure and fips != '29000' else []) + ([] if sure else ['last known'])
        else:
            expected = ['No day with 0.25 in']
        if not all(words in facts['title'] for words in expected):
            wrong.append((fips, facts['title'], expected))
        said = cell(panels[fips]['r7'], 'Last day with 0.25 in or more')
        if fips != '29000' and said != (short(date) + ('' if sure else ' (last known)') if date else 'Not available'):
            wrong.append((fips, 'the card says', said))
        card = cell(panels[fips]['r7'], 'Last 7 days')
        if card and card.endswith(' in') and None not in values[-7:] and abs(sum(values[-7:]) - float(card[:-3])) > 0.15:
            sums.append((fips, round(sum(values[-7:]), 2), card))
        if fips != '29000':
            for i, v in enumerate(values):
                state[i] += [v] if v is not None else []
    c.check('r7: the title and the card name the last day with 0.25 in or more', not wrong, wrong[:3])
    if same_morning(base):
        c.check("r7: the last 7 days add up to the card's 7-day total (0.15 in, in 95% of places)", len(sums) <= 6, sums[:4])
    off = [d for d, v, s in zip(days, file['rain']['29000'], state) if s and abs(v - sum(s) / len(s)) > 0.0101]
    c.check('r7: the statewide days are the mean of the counties', not off, off[:3])
