"""The 120-day charts against their file and the card. A county: the running totals, the gap now, and the day of the widest
gap. Statewide: the counties below and above normal, and their average gaps."""
import re

from dock_checks.r7 import cell, next_day, same_morning, says_no_data, short


def gap_of(card):
    """'1.96 in below normal' -> -1.96; None without a number."""
    found = re.match(r'([\d.]+) in (below|above) normal', card or '')
    return float(found.group(1)) * (-1 if found.group(2) == 'below' else 1) if found else None


def running(file, fips):
    """[(morning, rain since the start, normal since the start)] to the last day with data; a missing day adds nothing."""
    rows, fell, usual = [], 0, 0
    for day, r, n in zip(file['days'], file['rain'][fips], file['normal'][fips]):
        if r is not None and n is not None:
            fell, usual = fell + r, usual + n
        rows.append((next_day(day), fell, usual))
    while rows and file['rain'][fips][len(rows) - 1] is None:
        rows.pop()
    return rows


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/d120.json'), fetch(base, 'panels.json')
    if not file['days']:
        return says_no_data(c, lab, 'd120')
    compare = same_morning(base)
    wrong, far, ends, checked = [], [], {}, 0
    for fips in file['rain']:
        rows = running(file, fips)
        gaps = [fell - usual for _, fell, usual in rows]
        if len([v for v in file['rain'][fips] if v is not None]) < 110:
            continue
        card = gap_of(cell(panels[fips]['d120'], 'Last 120 days vs normal'))
        if compare and card is not None and len(rows) == 120 and None not in file['rain'][fips]:
            checked += 1
            if abs(card - gaps[-1]) > 0.5:
                far.append((fips, card, round(gaps[-1], 2)))
        if compare and len(rows) == 120:
            gaps[-1] = file['cards'].get(fips, gaps[-1])
            if card is not None and abs(card - gaps[-1]) > 0.006:
                wrong.append((fips, "not the card's number", card, gaps[-1]))
        ends[fips] = gaps
        if fips == '29000':
            continue
        facts = lab.build('d120', fips)
        table = facts['table']['rows']
        if [r[0] for r in table] != [r[0] for r in rows] or any(abs(t[2] - r[1]) > 0.006 or abs(t[3] - r[2]) > 0.006
                                                              for t, r in zip(table, rows)):
            wrong.append((fips, 'running totals differ'))
        now, low, title = gaps[-1], min(gaps), facts['title']
        if ('furthest behind' in title) != (now <= -1 and now - low >= 0.5):
            wrong.append((fips, title, round(now, 2), round(low, 2)))
        if 'furthest behind' in title:
            made_up = float(re.search(r'made up ([\d.]+) in', title).group(1))
            if f'on {short(rows[gaps.index(low)][0])} ' not in title or abs(made_up - (now - low)) > 0.051:
                wrong.append((fips, title, rows[gaps.index(low)][0], round(now - low, 2)))
        since = re.search(r'ahead of normal rain since (\w+ \d+)', title)
        if since:
            behind = max(i for i, g in enumerate(gaps) if g < 0)
            if since.group(1) != short(rows[behind + 1][0]) or now < 1:
                wrong.append((fips, title, rows[behind + 1][0]))
        most = max(gaps, key=abs)
        said = re.search(rf"{'below' if most < 0 else 'above'} normal: ([\d.]+) in", facts['summary'])
        if not said or abs(float(said.group(1)) - abs(most)) > 0.051:
            wrong.append((fips, facts['summary'], round(most, 2)))
    c.check('d120: running totals, the widest gap and the dates in the titles', not wrong, wrong[:3])
    if compare:
        c.check('d120: the daily files add up to the card (0.5 in, in 95% of places)', len(far) <= 6, (checked, far[:4]))

    facts = lab.build('d120', '29000')
    if '29000' not in ends or not facts['drawn']:
        return
    last = [g for f, g in ends.items() if f != '29000' and len(g) == len(ends['29000'])]
    groups = {'behind': [g for g in last if g[-1] <= -1], 'ahead': [g for g in last if g[-1] >= 1]}
    wrong = []
    for word, column in (('behind', 2), ('ahead', 3)):
        members = groups[word]
        said = re.search(rf'(\d+)(?: count\w+)? (?:is|are) {word}[a-z ]* by ([\d.]+) in', facts['title'])
        if not members:
            wrong += [(word, facts['title'])] if said else []
            continue
        means = [sum(g[i] for g in members) / len(members) for i in range(len(members[0]))]
        if not said or int(said.group(1)) != len(members) or abs(float(said.group(2)) - abs(means[-1])) > 0.051:
            wrong.append((word, facts['title'], len(members), round(means[-1], 2)))
        if any(abs(row[column] - mean) > 0.006 for row, mean in zip(facts['table']['rows'], means)):
            wrong.append((word, 'the table differs'))
    c.check('d120: statewide, the counties behind and ahead and their average gaps', not wrong, wrong)
