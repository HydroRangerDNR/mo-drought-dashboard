"""The 120-day chart against its file and the card: the running totals, the gap now, and the day of the widest gap."""
import re

from dock_checks.r7 import cell, short


def next_day(iso):
    import datetime as dt
    return (dt.date.fromisoformat(iso) + dt.timedelta(1)).isoformat()


def check(c, lab, base):
    from ui_dock import fetch
    file, panels = fetch(base, 'dock/d120.json'), fetch(base, 'panels.json')
    wrong, far, checked = [], [], 0
    for fips, rain in file['rain'].items():
        facts = lab.build('d120', fips)
        fell = usual = 0
        rows, gaps = [], []
        for day, r, n in zip(file['days'], rain, file['normal'][fips]):
            if r is None or n is None:
                break
            fell, usual = fell + r, usual + n
            rows.append((next_day(day), fell, usual))
            gaps.append(fell - usual)
        table = facts['table']['rows']
        if [r[0] for r in table] != [r[0] for r in rows] or any(abs(t[2] - r[1]) > 0.006 or abs(t[3] - r[2]) > 0.006
                                                              for t, r in zip(table, rows)):
            wrong.append((fips, 'running totals differ'))
        now, low, title = gaps[-1], min(gaps), facts['title']
        if ('furthest behind' in title) != (now <= -1 and now - low >= 0.5):
            wrong.append((fips, title, round(now, 2), round(low, 2)))
        if 'furthest behind' in title and (f'on {short(rows[gaps.index(low)][0])} ' not in title or f'up {now - low:.1f} in' not in title):
            wrong.append((fips, title, rows[gaps.index(low)][0], round(now - low, 2)))
        since = re.search(r'ahead of normal rain since (\w+ \d+)', title)
        if since:
            behind = max(i for i, g in enumerate(gaps) if g < 0)
            if since.group(1) != short(rows[behind + 1][0]) or now < 1:
                wrong.append((fips, title, rows[behind + 1][0]))
        card = re.match(r'([\d.]+) in (below|above) normal', cell(panels[fips]['d120'], 'Last 120 days vs normal') or '')
        if card and len(rows) == 120:
            checked += 1
            value = float(card.group(1)) * (-1 if card.group(2) == 'below' else 1)
            if abs(value - now) > 0.5:
                far.append((fips, value, round(now, 2)))
    c.check('d120: running totals, the widest gap and the dates in the titles', not wrong, wrong[:3])
    c.check("d120: the gap now agrees with the card (0.5 in, in 95% of places)", len(far) <= 6, (checked, far[:4]))
