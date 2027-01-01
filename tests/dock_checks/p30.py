"""The 30-day rain chart: its last 13 bars against the daily files of the 120-day chart (the older ones are made the same
way), its last bar against the card, and the title's dry weeks against the bars."""
import datetime as dt
import re

from dock_checks.r7 import cell, next_day, same_morning, says_no_data, short


def check(c, lab, base):
    from ui_dock import fetch
    file, daily, panels = (fetch(base, name) for name in ('dock/p30.json', 'dock/d120.json', 'panels.json'))
    weeks = file['weeks']
    if not weeks:
        return says_no_data(c, lab, 'p30')
    first = dt.date.fromisoformat(weeks[0])
    c.check('p30: 52 weeks in a row', weeks == [(first + dt.timedelta(7 * n)).isoformat() for n in range(52)], weeks[:3])
    ends = [next_day(d) for d in daily['days']]
    compare = same_morning(base)
    apart, cards, wrong = [], [], []
    sums = {w: [] for w in weeks}
    for fips, values in file['percent'].items():
        for week, value in zip(weeks[:-1], values):          # the last is the card's own, which can be a point or two off
            if week in ends and ends.index(week) >= 29 and fips != '29000':
                window = slice(ends.index(week) - 29, ends.index(week) + 1)
                known = [(r, n) for r, n in zip(daily['rain'][fips][window], daily['normal'][fips][window]) if r is not None]
                own = 100 * sum(r for r, _ in known) / sum(n for _, n in known) if len(known) >= 27 else None
                if (own is None) != (value is None) or own is not None and abs(own - value) > 0.75:
                    apart.append((fips, week, value, own))
        if fips != '29000':
            for week, value in zip(weeks, values):
                sums[week] += [value] if value is not None else []
        card = cell(panels[fips]['p30'], 'Last 30 days, % of normal')
        if compare and card and card.endswith('%') and card != f'{values[-1]}%':
            cards.append((fips, card, values[-1]))
        if all(v is None for v in values):
            continue
        facts = lab.build('p30', fips)
        title, table = facts['title'], facts['table']['rows']
        if table != [[w, v] for w, v in zip(weeks, values)]:
            wrong.append((fips, 'the table differs from the file'))
        if None in values:
            continue                                          # the claims below need every week
        marks = ''.join('d' if v < 90 else '.' for v in values)
        now = re.search(r'd*$', marks).group(0)
        before = re.search(r'(d*)(\.*)$', marks)
        if f'Below normal: {marks.count("d")} week' not in facts['key'][0]['text']:
            wrong.append((fips, 'the key', facts['key'][0]['text'], marks.count('d')))
        if 'd' not in marks:
            expected = 'has kept up with normal for all 52 weeks'
        elif len(now) >= 4:
            expected = f'has been below normal for {len(now)} weeks, since {short(weeks[-len(now)])}' if len(now) < 52 else 'for all 52 weeks'
        elif now:
            expected = f'again, as in {marks.count("d")} of the last 52 weeks' if marks.count('d') > len(now) else 'is below normal'
        else:
            since = short(weeks[-len(before.group(2))])
            expected = (f'has kept up since {since}, after {len(before.group(1))} weeks below normal'
                        if len(before.group(1)) >= 4 and len(before.group(2)) <= 13 else f'has kept up with normal since {since}')
        if not title.endswith(expected):
            wrong.append((fips, title, expected))
    c.check('p30: the bars are the sums of the daily files', not apart, apart[:3])
    c.check("p30: the last bar is the card's number", not cards, cards[:3])
    off = [w for w, v in zip(weeks, file['percent']['29000']) if sums[w] and abs(v - sum(sums[w]) / len(sums[w])) > 1.01]
    c.check('p30: the statewide bars are the mean of the counties', not off, off[:3])
    c.check('p30: the title and the key match the bars', not wrong, wrong[:3])
